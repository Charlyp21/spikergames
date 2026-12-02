"""Adquisición y procesamiento EMG en tiempo real para Backyard Brains Human SpikerBox."""

from __future__ import annotations

import math
import random
import threading
import time
from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import List, Optional, Tuple

import numpy as np
from scipy import signal
import serial
import serial.tools.list_ports

BACKYARD_BRAINS_VID = 0x2E73
OUTPUT_DIR = Path("registros_emg")
OUTPUT_DIR.mkdir(exist_ok=True)


@dataclass
class PortInfo:
    device: str
    description: str
    vid_pid: str
    is_backyard_brains: bool

    @property
    def label(self) -> str:
        tag = " [Backyard Brains]" if self.is_backyard_brains else ""
        desc = self.description or "Puerto serial"
        if len(desc) > 34:
            desc = desc[:31] + "..."
        return f"{self.device} — {desc}{tag}"


def listar_puertos_serial() -> List[PortInfo]:
    """Devuelve la lista de puertos seriales disponibles, priorizando Backyard Brains."""
    puertos = list(serial.tools.list_ports.comports())
    result: List[PortInfo] = []
    for p in puertos:
        is_bb = p.vid == BACKYARD_BRAINS_VID
        vid_pid = f"{p.vid:04X}:{p.pid:04X}" if (p.vid is not None and p.pid is not None) else "N/A"
        result.append(
            PortInfo(
                device=p.device,
                description=p.description or "",
                vid_pid=vid_pid,
                is_backyard_brains=is_bb,
            )
        )
    # Ordenar: Backyard Brains primero, luego USB/ACM, luego el resto
    def sort_key(info: PortInfo):
        dev = info.device.lower()
        usb_prio = 0 if ("acm" in dev or "usb" in dev or "com" in dev) else 1
        return (0 if info.is_backyard_brains else 1, usb_prio, info.device)

    result.sort(key=sort_key)
    return result


def detectar_spikerbox(puerto_manual: Optional[str] = None) -> Optional[str]:
    """Autodetecta el puerto serial del Human SpikerBox."""
    if puerto_manual:
        return puerto_manual
    puertos = list(serial.tools.list_ports.comports())
    for p in puertos:
        if p.vid == BACKYARD_BRAINS_VID:
            return p.device
    keywords = ("spiker", "backyard", "stm", "usb serial", "cdc", "arduino")
    for p in puertos:
        desc = f"{p.description} {p.manufacturer or ''}".lower()
        if any(k in desc for k in keywords):
            return p.device
    return puertos[0].device if len(puertos) == 1 else None


class RingBuffer:
    """Búfer circular eficiente basado en NumPy."""

    def __init__(self, capacity: int):
        self.capacity = int(capacity)
        self.data = np.zeros(self.capacity, dtype=np.float32)
        self.idx = 0
        self.filled = 0

    def extend(self, values: np.ndarray):
        arr = np.asarray(values, dtype=np.float32)
        n = len(arr)
        if n == 0:
            return
        if n >= self.capacity:
            self.data[:] = arr[-self.capacity :]
            self.idx = 0
            self.filled = self.capacity
            return
        end = self.idx + n
        if end <= self.capacity:
            self.data[self.idx : end] = arr
        else:
            first = self.capacity - self.idx
            self.data[self.idx :] = arr[:first]
            self.data[: n - first] = arr[first:]
        self.idx = end % self.capacity
        self.filled = min(self.capacity, self.filled + n)

    def get_last(self, n: int) -> np.ndarray:
        n = min(int(n), self.filled)
        if n <= 0:
            return np.empty(0, dtype=np.float32)
        start = (self.idx - n) % self.capacity
        if start < self.idx:
            return self.data[start : self.idx].copy()
        return np.concatenate((self.data[start:], self.data[: self.idx]))


class EMGProcessor:
    """Filtrado en tiempo real con estado continuo (pasa-banda + notch + envolvente RMS)."""

    def __init__(
        self,
        fs: float = 5000.0,
        lowcut: float = 20.0,
        highcut: float = 450.0,
        notch_freq: float = 60.0,
        notch_q: float = 30.0,
        env_window_ms: float = 60.0,
    ):
        self.fs = float(fs)
        nyq = 0.5 * self.fs

        low = max(1.0, min(lowcut, nyq * 0.4))
        high = min(highcut, nyq * 0.92)
        self.bp_sos = signal.butter(4, [low / nyq, high / nyq], btype="bandpass", output="sos")
        self.bp_zi = np.zeros((self.bp_sos.shape[0], 2), dtype=np.float64)

        self.notch_filters = []
        for mult in (1.0, 2.0):
            f0 = notch_freq * mult
            if 1.0 < f0 < nyq * 0.95:
                b, a = signal.iirnotch(f0, notch_q, self.fs)
                sos = signal.tf2sos(b, a)
                zi = np.zeros((sos.shape[0], 2), dtype=np.float64)
                self.notch_filters.append([sos, zi])

        tau = max(env_window_ms / 1000.0, 0.005)
        alpha = math.exp(-1.0 / (self.fs * tau))
        self.env_b = np.array([1.0 - alpha], dtype=np.float64)
        self.env_a = np.array([1.0, -alpha], dtype=np.float64)
        self.env_zi = np.zeros(1, dtype=np.float64)

    def process(self, raw_chunk: np.ndarray) -> Tuple[np.ndarray, np.ndarray]:
        x = np.asarray(raw_chunk, dtype=np.float64)
        if x.size == 0:
            empty = np.empty(0, dtype=np.float32)
            return empty, empty

        y, self.bp_zi = signal.sosfilt(self.bp_sos, x, zi=self.bp_zi)
        for nf in self.notch_filters:
            y, nf[1] = signal.sosfilt(nf[0], y, zi=nf[1])

        power, self.env_zi = signal.lfilter(self.env_b, self.env_a, y * y, zi=self.env_zi)
        env = np.sqrt(np.maximum(power, 0.0))
        return y.astype(np.float32), env.astype(np.float32)


class HumanSpikerBoxStream:
    """Adquisición en segundo plano para Backyard Brains Human SpikerBox (o simulador)."""

    ESC_START = bytes([255, 255, 1, 1, 128, 255])
    ESC_END = bytes([255, 255, 1, 1, 129, 255])

    def __init__(
        self,
        port: Optional[str] = None,
        baudrate: int = 230400,
        sample_rate: int = 5000,
        num_channels: int = 1,
        channel_index: int = 0,
        resolution_bits: int = 14,
        simulate: bool = False,
        sim_mode: str = "burst",  # "burst" o "continuous"
        buffer_seconds: float = 12.0,
        notch_freq: float = 60.0,
        lowcut: float = 20.0,
        highcut: float = 450.0,
        env_window_ms: float = 60.0,
    ):
        self.port = port
        self.baudrate = baudrate
        self.sample_rate = int(sample_rate)
        self.num_channels = int(num_channels)
        self.channel_index = min(int(channel_index), self.num_channels - 1)
        self.resolution_bits = int(resolution_bits)
        self.midpoint = float(1 << (self.resolution_bits - 1))
        self.simulate = bool(simulate)
        self.sim_mode = sim_mode
        self.notch_freq = float(notch_freq)

        cap = int(self.sample_rate * buffer_seconds)
        self.raw_buf = RingBuffer(cap)
        self.filt_buf = RingBuffer(cap)
        self.env_buf = RingBuffer(cap)

        self.processor = EMGProcessor(
            fs=self.sample_rate,
            lowcut=lowcut,
            highcut=highcut,
            notch_freq=self.notch_freq,
            env_window_ms=env_window_ms,
        )

        self._lock = threading.Lock()
        self._stop_event = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._ser = None
        self._rx_buf = bytearray()

        self.current_envelope = 0.0
        self.total_samples = 0
        self.start_time: Optional[float] = None
        self.device_messages: List[str] = []
        self.last_error: Optional[str] = None

        # Simulador: modo pulsos y modo continuo
        self._sim_t = 0.0
        self._sim_burst_remaining = 0
        self._sim_burst_total = 1
        self._sim_auto_bursts = False
        self._sim_next_burst = 1.2
        self._sim_auto_wave = False
        self._sim_force_level = 0.0

        # Grabación CSV
        self._rec_file = None
        self._rec_path: Optional[Path] = None
        self._rec_downsample = 5
        self._pending_event = ""

    @property
    def is_running(self) -> bool:
        return self._thread is not None and self._thread.is_alive()

    def start(self):
        if self.is_running:
            return
        self._stop_event.clear()
        self.last_error = None
        self.total_samples = 0
        self.device_messages.clear()
        self._rx_buf.clear()

        if not self.simulate:
            target_port = self.port or detectar_spikerbox()
            if not target_port:
                raise RuntimeError(
                    "No se encontró ningún puerto serial para el Human SpikerBox. "
                    "Conéctalo por USB, cierra Spike Recorder o activa el Modo Simulación."
                )
            self.port = target_port
            self._ser = serial.Serial(self.port, baudrate=self.baudrate, timeout=0.05)
            time.sleep(0.12)
            self._ser.reset_input_buffer()
            try:
                self._ser.write(b"hwt:;\n")
                time.sleep(0.04)
                self._ser.write(f"conf s:{self.sample_rate};c:{self.num_channels};\n".encode("ascii"))
            except Exception:
                pass

        self.start_time = time.perf_counter()
        target = self._sim_loop if self.simulate else self._serial_loop
        self._thread = threading.Thread(target=target, daemon=True)
        self._thread.start()

    def stop(self):
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=1.5)
            self._thread = None
        self.stop_recording()
        if self._ser is not None:
            try:
                self._ser.close()
            except Exception:
                pass
            self._ser = None

    def inject_simulated_burst(self, duration_s: float = 0.24):
        n = max(1, int(duration_s * self.sample_rate))
        self._sim_burst_total = n
        self._sim_burst_remaining = n

    def set_sim_auto_bursts(self, enabled: bool):
        self._sim_auto_bursts = bool(enabled)

    def set_sim_auto_wave(self, enabled: bool):
        self._sim_auto_wave = bool(enabled)

    def set_sim_force_level(self, level: float):
        self._sim_force_level = float(max(0.0, min(1.0, level)))

    def start_recording(self, filepath: Optional[Path] = None, downsample: int = 5) -> Path:
        self.stop_recording()
        if filepath is None:
            ts = datetime.now().strftime("%Y%m%d_%H%M%S")
            filepath = OUTPUT_DIR / f"emg_{ts}.csv"
        filepath = Path(filepath)
        filepath.parent.mkdir(parents=True, exist_ok=True)
        with self._lock:
            self._rec_downsample = max(1, int(downsample))
            self._rec_path = filepath
            self._rec_file = open(filepath, "w", newline="", encoding="utf-8")
            self._rec_file.write("timestamp_s,raw_emg,filtered_emg,envelope,event\n")
        return filepath

    def mark_event(self, label: str):
        with self._lock:
            self._pending_event = label

    def stop_recording(self) -> Optional[Path]:
        with self._lock:
            if self._rec_file is not None:
                try:
                    self._rec_file.flush()
                    self._rec_file.close()
                except Exception:
                    pass
                self._rec_file = None
        return self._rec_path

    def _strip_escape_messages(self):
        while True:
            start = self._rx_buf.find(self.ESC_START)
            if start == -1:
                break
            end = self._rx_buf.find(self.ESC_END, start + len(self.ESC_START))
            if end == -1:
                if len(self._rx_buf) - start > 256:
                    del self._rx_buf[start : start + len(self.ESC_START)]
                    continue
                break
            msg_bytes = bytes(self._rx_buf[start + len(self.ESC_START) : end])
            msg = msg_bytes.decode("ascii", errors="ignore").strip()
            if msg:
                self.device_messages.append(msg)
            del self._rx_buf[start : end + len(self.ESC_END)]

    def _decode_frames(self) -> np.ndarray:
        self._strip_escape_messages()
        frame_size = 2 * self.num_channels
        buf = self._rx_buf
        n = len(buf)
        if n < frame_size:
            return np.empty(0, dtype=np.float32)

        safe_limit = n
        esc_pos = buf.find(self.ESC_START)
        if esc_pos != -1:
            safe_limit = esc_pos

        samples = []
        i = 0
        ch_offset = 2 * self.channel_index
        hi_mask = 0x7F if self.resolution_bits > 10 else 0x07

        while i + frame_size <= safe_limit:
            if (buf[i] & 0x80) == 0:
                i += 1
                continue
            valid = True
            for k in range(1, frame_size):
                if (buf[i + k] & 0x80) != 0:
                    i += k
                    valid = False
                    break
            if not valid:
                continue

            b_hi = buf[i + ch_offset] & hi_mask
            b_lo = buf[i + ch_offset + 1] & 0x7F
            val = (b_hi << 7) | b_lo
            samples.append(val - self.midpoint)
            i += frame_size

        if i > 0:
            del buf[:i]
        return np.asarray(samples, dtype=np.float32)

    def _ingest_samples(self, raw_samples: np.ndarray):
        if raw_samples.size == 0:
            return
        filt, env = self.processor.process(raw_samples)
        t_now = time.perf_counter() - (self.start_time or time.perf_counter())

        with self._lock:
            self.raw_buf.extend(raw_samples)
            self.filt_buf.extend(filt)
            self.env_buf.extend(env)
            self.total_samples += len(raw_samples)
            self.current_envelope = float(env[-1])

            if self._rec_file is not None:
                step = self._rec_downsample
                dt = 1.0 / self.sample_rate
                n = len(raw_samples)
                t0 = t_now - n * dt
                lines = []
                ev = self._pending_event
                self._pending_event = ""
                for idx in range(0, n, step):
                    ev_str = ev if idx == 0 else ""
                    lines.append(
                        f"{t0 + idx * dt:.5f},{raw_samples[idx]:.2f},{filt[idx]:.2f},{env[idx]:.2f},{ev_str}\n"
                    )
                self._rec_file.writelines(lines)

    def _serial_loop(self):
        try:
            while not self._stop_event.is_set():
                waiting = self._ser.in_waiting
                chunk = self._ser.read(waiting if waiting > 0 else 64)
                if chunk:
                    self._rx_buf.extend(chunk)
                    samples = self._decode_frames()
                    if samples.size > 0:
                        self._ingest_samples(samples)
                else:
                    time.sleep(0.002)
        except Exception as e:
            self.last_error = str(e)

    def _sim_loop(self):
        chunk_n = max(1, int(self.sample_rate * 0.015))
        dt = 1.0 / self.sample_rate
        while not self._stop_event.is_set():
            loop_start = time.perf_counter()
            t = self._sim_t + np.arange(chunk_n) * dt
            self._sim_t += chunk_n * dt

            if self.sim_mode == "continuous":
                if self._sim_auto_wave:
                    force = 0.5 * (1.0 - np.cos(2.0 * np.pi * 0.30 * t))
                    force = np.clip(force, 0.0, 1.0)
                else:
                    force = self._sim_force_level
                emg_amp = 22.0 + 300.0 * force
                sig = np.random.normal(0.0, 1.0, chunk_n) * emg_amp + 45.0 * np.sin(
                    2.0 * np.pi * self.notch_freq * t
                )
            else:
                sig = np.random.normal(0.0, 22.0, chunk_n) + 45.0 * np.sin(
                    2.0 * np.pi * self.notch_freq * t
                )
                if self._sim_auto_bursts and self._sim_t >= self._sim_next_burst:
                    self.inject_simulated_burst(duration_s=random.uniform(0.20, 0.30))
                    self._sim_next_burst = self._sim_t + random.uniform(1.8, 3.0)
                if self._sim_burst_remaining > 0:
                    k = min(chunk_n, self._sim_burst_remaining)
                    prog = np.linspace(
                        1.0 - self._sim_burst_remaining / self._sim_burst_total,
                        1.0 - (self._sim_burst_remaining - k) / self._sim_burst_total,
                        k,
                    )
                    win = np.sin(np.pi * np.clip(prog, 0.0, 1.0))
                    sig[:k] += np.random.normal(0.0, 380.0, k) * win
                    self._sim_burst_remaining -= k

            self._ingest_samples(sig.astype(np.float32))
            elapsed = time.perf_counter() - loop_start
            time.sleep(max(0.0, 0.015 - elapsed))

    def get_windows(self, seconds: float = 3.0) -> Tuple[np.ndarray, np.ndarray, np.ndarray]:
        n = int(self.sample_rate * seconds)
        with self._lock:
            return self.raw_buf.get_last(n), self.filt_buf.get_last(n), self.env_buf.get_last(n)

    def get_effective_fs(self) -> float:
        if not self.start_time:
            return 0.0
        elapsed = max(1e-6, time.perf_counter() - self.start_time)
        return self.total_samples / elapsed
