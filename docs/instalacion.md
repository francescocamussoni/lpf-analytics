# Instalación

Paquete único `lpf` (Python 3.11+). El núcleo (`lpf.core`) no arrastra dependencias de
terceros; cada dominio se habilita con un extra.

## Entorno

```powershell
python -m venv .venv
.venv\Scripts\activate          # Windows
# source .venv/bin/activate     # Linux / macOS
```

Instalación editable desde la raíz del repositorio:

```powershell
pip install -e ".[EXTRA]"
```

## Extras

| Extra | Qué habilita | Dependencias típicas |
|-------|----------------|----------------------|
| *(ninguno)* | `import lpf`, `lpf.configure`, resolución de la raíz de datos | solo biblioteca estándar |
| `scraping` | `lpf scrape …`, `import lpf.scraping` | Typer, Playwright, Pydantic, PyYAML, Rich |
| `analytics` | `lpf analyze …`, `import lpf.analytics` | pandas, numpy, matplotlib, mplsoccer, scikit-learn, scipy, networkx |
| `cli` | el comando `lpf` (Typer) sin el stack científico ni el navegador | Typer |
| `all` | scraping + analytics + cli | unión de los anteriores |
| `dev` | pytest, ruff, mypy | herramientas de desarrollo |

Combinaciones habituales:

```powershell
pip install -e ".[all]"           # ciclo completo
pip install -e ".[all,dev]"       # más la suite de tests
pip install -e ".[analytics]"     # solo análisis sobre datos ya recolectados
pip install -e ".[scraping]"      # solo recolección
```

`all` no incluye `dev`. Para contribuir: `pip install -e ".[all,dev]"`.

## Chromium (solo recolección)

El extra `scraping` usa Playwright. Tras instalarlo, bajá el navegador **una vez por máquina**:

```powershell
playwright install chromium
```

Sin Chromium, `lpf scrape discover` y `lpf scrape events` fallan al abrir el navegador (código de
salida 3). `lpf scrape status` y todo `lpf analyze` no lo necesitan.

No hace falta instalar Chromium si solo usás el extra `analytics`.

## Extra faltante

Si invocás un grupo cuyo extra no está instalado, el comando termina con código **4** y un
mensaje que nombra el extra y el `pip install`. No aparece un `ImportError` crudo.

```text
This command requires the 'scraping' extra.
Install it with: pip install "lpf[scraping]"
```

## Raíz de datos

No hay rutas de máquina en el código. La cascada es:

1. Flag `--data-dir` o `lpf.configure(data_root=…)`
2. Variable de entorno `LPF_DATA_ROOT`
3. Directorio `./data` relativo al directorio de trabajo

```powershell
$env:LPF_DATA_ROOT = ".\data"
```

Plantilla versionada: copiá [`.env.example`](../.env.example) a `.env` (gitignored) y cargá
`LPF_DATA_ROOT` en la sesión. El paquete **no** lee `.env` solo; tiene que estar en el
entorno del proceso.

El scraper **crea** esa raíz si no existe. El análisis **exige** que exista y que tenga eventos
para los selectores pedidos.

## Verificar

```powershell
python -c "import lpf; print(lpf.__version__)"
python -c "import lpf.analytics, lpf.scraping; print('ambos dominios OK')"
lpf --version
```

Siguiente: [cli.md](cli.md) y el [ciclo en el README](../README.md).
