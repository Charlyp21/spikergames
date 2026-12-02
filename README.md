# NeuroSpiker Games

Suite de minijuegos controlados en tiempo real mediante electromiografía superficial (**EMG**) usando el **Backyard Brains Human SpikerBox** — con **Modo Simulación** integrado para probar y jugar sin necesidad de hardware.

Incluye una aplicación gráfica unificada (**NeuroSpiker Games**) y tres notebooks de Jupyter independientes para experimentación y análisis espectral de señal.

---

## Características Principales

- **3 Minijuegos EMG en tiempo real (60 FPS):**
  - **EMG Dino Runner:** control por umbral con histéresis (`60 ms`).
  - **EMG Flappy Bird:** control por pulsos rápidos (`50 ms`) con ciclo dinámico Día → Atardecer → Noche.
  - **EMG Car Steering:** control proporcional continuo (`120 ms`) con 3 vidas, monedas y modos `DIRECCION` / `POSICION`.
- **Autodetección USB:** detecta automáticamente el **Human SpikerBox** (`VID 0x2E73`), soporta ADC de 14 y 10 bits, filtro pasa-banda Butterworth (20–450 Hz) y filtro Notch de 60/50 Hz + 2.º armónico.
- **Modo Simulación integrado:** permite probar toda la interfaz, calibración y minijuegos usando el teclado (`ESPACIO`) sin conectar ningún dispositivo.
- **Calibración guiada por juego (9 s):** mide tu ruido basal en reposo y tu contracción activa para calcular umbrales personalizados.
- **Interfaz Cyberpunk Telemetry Dual-Theme:** alterna instantáneamente entre modo oscuro y claro con la tecla **`T`**.
- **Registro automático en CSV:** guarda cada partida a ~1000 Hz en `registros_emg/` con señal cruda, filtrada, envolvente RMS y eventos del juego.

---

## Estructura del Proyecto

```text
spikergames/
├── neurospiker_games.py        # Aplicación gráfica principal (Setup -> Hub Carrusel -> Calibración -> Juegos)
├── neurospiker/
│   ├── __init__.py
│   ├── emg.py                  # Lector USB Backyard Brains (14/10 bits), filtros EMG, simulador y CSV
│   ├── ui.py                   # Componentes gráficos in-game y osciloscopio en vivo
│   └── games.py                # Los 3 minijuegos: Dino Runner, Flappy Bird y Car Steering
├── emg_dino_spikerbox.ipynb    # Notebook independiente: EMG Dino Runner + análisis
├── emg_flappy_spikerbox.ipynb  # Notebook independiente: EMG Flappy Bird + análisis
├── emg_car_spikerbox.ipynb     # Notebook independiente: EMG Car Steering + análisis
├── requirements.txt            # Dependencias de Python
├── .gitignore                  # Excluye .venv, caché de Python y grabaciones CSV locales
├── README.md                   # Esta guía
└── registros_emg/              # (Se crea automáticamente) Grabaciones CSV de cada partida
```

---

## Requisitos

### Software
- **Python 3.10 o superior** (probado en Python 3.11 – 3.14).
- **Git** (para clonar el repositorio; alternativamente puedes descargar el ZIP desde GitHub).
- Sistema operativo con entorno gráfico (Linux X11/Wayland, Windows 10/11 o macOS).
- Dependencias listadas en `requirements.txt`:
  - `pyserial>=3.5` — comunicación USB serial
  - `numpy>=1.26` — búfer circular y procesamiento numérico
  - `scipy>=1.11` — filtro pasa-banda Butterworth 20–450 Hz y filtros Notch 50/60 Hz
  - `matplotlib>=3.8` — gráficas y espectro PSD en los notebooks
  - `pygame-ce>=2.5.0` — motor gráfico y minijuegos a 60 FPS (**usar `pygame-ce`**, no `pygame` clásico)
  - `ipykernel>=6.29` — opcional, para ejecutar los notebooks `.ipynb`

### Hardware (opcional si usas Modo Simulación)
- **Backyard Brains Human SpikerBox** encendido y conectado por cable USB de datos (`VID = 0x2E73`).
- 3 electrodos EMG:
  - **2 electrodos activos (rojo/negro):** separados ~2–3 cm sobre el vientre muscular del antebrazo (flexores de dedos/muñeca).
  - **1 electrodo de referencia/tierra (blanco o pinza):** sobre el dorso de la mano o hueso de la muñeca (zona sin músculo).
- **Importante:** cierra *Spike Recorder* antes de iniciar NeuroSpiker Games, ya que solo un programa puede usar el puerto serial a la vez.

---

## Cómo Descargar e Instalar

### 1. Clonar el repositorio

```bash
git clone https://github.com/Charlyp21/spikergames.git
cd spikergames
```

> Si no tienes Git instalado, puedes hacer clic en **`Code` → `Download ZIP`** en GitHub, descomprimir la carpeta y abrir una terminal dentro de ella.

### 2. Crear el entorno virtual e instalar dependencias

#### Linux / macOS
```bash
# Crear y activar el entorno virtual
python3 -m venv .venv
source .venv/bin/activate

# Actualizar pip e instalar dependencias
pip install --upgrade pip
pip install -r requirements.txt

# (Opcional) Registrar kernel de Jupyter para los notebooks
python -m ipykernel install --user --name emg-spikerbox --display-name "Python (.venv EMG SpikerBox)"
```

#### Windows (PowerShell)
```powershell
# Crear y activar el entorno virtual
python -m venv .venv
.\.venv\Scripts\Activate.ps1

# Actualizar pip e instalar dependencias
pip install --upgrade pip
pip install -r requirements.txt

# (Opcional) Registrar kernel de Jupyter para los notebooks
python -m ipykernel install --user --name emg-spikerbox --display-name "Python (.venv EMG SpikerBox)"
```

> **Nota en Windows:** si PowerShell bloquea la activación del entorno virtual, ejecuta una sola vez:
> `Set-ExecutionPolicy -Scope CurrentUser RemoteSigned`

### 3. Permisos de puerto serial (solo Linux con hardware real)

Si al conectar el Human SpikerBox aparece `PermissionError` al abrir `/dev/ttyACM0` o `/dev/ttyUSB0`, agrega tu usuario al grupo serial correspondiente y cierra/abre sesión:

- **Arch / Manjaro / EndeavourOS:**
  ```bash
  sudo usermod -aG uucp $USER
  ```
- **Ubuntu / Debian / Fedora:**
  ```bash
  sudo usermod -aG dialout $USER
  ```

---

## Cómo Ejecutar la Aplicación

Con el entorno virtual `.venv` activado:

```bash
python neurospiker_games.py
```

También puedes ejecutarla directamente sin activar el entorno:

- **Linux / macOS:** `.venv/bin/python neurospiker_games.py`
- **Windows:** `.\.venv\Scripts\python.exe neurospiker_games.py`

Para abrir los notebooks independientes (`emg_*_spikerbox.ipynb`), ábrelos en VS Code o Jupyter Lab seleccionando el kernel **`Python (.venv EMG SpikerBox)`**.

---

## Instructivo de Uso

Al iniciar `neurospiker_games.py` se abre una ventana de `1280 × 740` con un flujo de 4 pantallas (puedes pulsar **`T`** en cualquier pantalla del menú para alternar entre tema oscuro y claro):

### Paso 1 — Configuración y Prueba de Señal (Setup)
1. **Fuente EMG:**
   - **Con Human SpikerBox:** el puerto se autodetecta buscando `VID 0x2E73`. También puedes pulsar **`Autodetectar`** o seleccionar otro puerto de la lista.
   - **Sin hardware:** activa **`Modo Simulación`**.
2. **Ajustes rápidos:**
   - **Notch:** `60 Hz` (América) o `50 Hz` (Europa / Sudamérica).
   - **ADC:** `14 bits` (Human SpikerBox) o `10 bits` (Muscle SpikerShield / modelos clásicos).
   - **LOG CSV:** activa o desactiva el guardado automático de cada partida en `registros_emg/`.
3. **Monitor en vivo:** verifica en el osciloscopio derecho la señal EMG filtrada y la envolvente RMS. En modo simulación puedes pulsar **`ESPACIO`** para inyectar contracciones de prueba.
4. Pulsa **`Continuar al Hub`**.

### Paso 2 — Hub Carrusel
- Navega entre los **3 minijuegos** con el ratón o las flechas **`←` / `→`**.
- Elige **`Calibrar y Jugar`** (recomendado al iniciar o al recolocar electrodos) o **`Jugar directo`** (usa la última calibración o valores base).

### Paso 3 — Calibración Específica por Juego (9 segundos)
- **Fase 1 (4 s):** mantén el brazo completamente relajado para medir el ruido basal.
- **Fase 2 (5 s):** realiza la contracción indicada para el juego elegido:
  - **Dino Runner:** 2–3 contracciones firmes y breves → calcula umbral de disparo y rearme.
  - **Flappy Bird:** 3–4 pulsos cortos y rápidos → calcula un umbral ágil (`50 ms`).
  - **Car Steering:** sostén una contracción cómoda (~70%) durante 3–4 s → calcula las zonas `Reposo ↑`, `Media →` y `Fuerza ↓`.
- Al terminar, revisa la traza EMG con los umbrales calculados y elige iniciar o recalibrar.

### Paso 4 — Los 3 Minijuegos y Controles

| Juego | Control EMG | Cómo jugar | Teclas en vivo |
| :--- | :--- | :--- | :--- |
| **EMG Dino Runner** | Umbral + Histéresis (`60 ms`) | Contrae el músculo para saltar cactus y pterodáctilos; relaja brevemente para rearmar el salto. | `↑`/`↓` Umbral · `ESPACIO` Salto/Sim · `R` Reiniciar · `ESC` Hub |
| **EMG Flappy Bird** | Pulsos rápidos (`50 ms`) | Cada pulso breve produce un saltito en el aire para cruzar las tuberías. | `↑`/`↓` Umbral · `ESPACIO` Saltito/Sim · `R` Reiniciar · `ESC` Hub |
| **EMG Car Steering** | Fuerza proporcional continua (`120 ms`) | **Reposo** sube (`↑`), **fuerza media** avanza recto (`→`) y **fuerza alta** baja (`↓`). Esquiva obstáculos (3 vidas) y recoge monedas. | `M` Modo (`DIRECCION`/`POSICION`) · `↑`/`↓` Sensibilidad · `ESPACIO` (mantener en Sim) · `R` Reiniciar · `ESC` Hub |

---

## Grabaciones CSV y Análisis Posterior

Con **`LOG CSV`** activado, cada partida guarda automáticamente un archivo en `registros_emg/` (por ejemplo `partida_dino_*.csv`, `partida_flappy_*.csv`, `partida_carro_*.csv`) muestreado a ~1000 Hz con las columnas:

```csv
timestamp_s,raw_emg,filtered_emg,envelope,event
```

Los eventos registrados incluyen `JUMP_EMG`, `FLAP_EMG`, `SCORE`, `COIN`, `HIT`, `GAME_OVER`, `MODE_DIRECCION` / `MODE_POSICION` y `RESTART`. Puedes graficar estos archivos (señal cruda, filtrada, envolvente y PSD de Welch) usando las celdas de análisis de los notebooks `.ipynb`.

---

## Solución de Problemas Frecuentes

- **No se detecta el Human SpikerBox:** verifica que esté encendido, conectado con un cable USB de datos (no solo carga) y que *Spike Recorder* esté cerrado.
- **Error de permisos en Linux (`/dev/ttyACM0`):** agrega tu usuario al grupo `uucp` (Arch) o `dialout` (Debian/Ubuntu/Fedora) y reinicia sesión.
- **Mucho ruido basal en reposo:** verifica el filtro Notch (`60 Hz` vs `50 Hz`), revisa que el electrodo de tierra esté sobre hueso (muñeca/dorso de la mano) y aléjate de cargadores mal aislados.
- **El juego está muy sensible o cuesta disparar:** usa las flechas **`↑` / `↓`** dentro del juego para ajustar el umbral o la sensibilidad en tiempo real.
- **Verificación rápida sin abrir ventana (headless):**
  ```bash
  SDL_VIDEODRIVER=dummy SDL_AUDIODRIVER=dummy .venv/bin/python -c "
  import serial, numpy, scipy, matplotlib, pygame
  import neurospiker_games as app
  pygame.init()
  pygame.display.set_mode((app.WIN_W, app.WIN_H))
  app.load_cyber_fonts()
  pygame.quit()
  print('OK NeuroSpiker Games ->', pygame.version.ver, app.WIN_W, 'x', app.WIN_H)
  "
  ```
