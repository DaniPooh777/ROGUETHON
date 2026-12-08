![Logo](assets/images/ROGUETHON_logo_Github.png)

**ROGUETHON** es un juego de tipo *roguelike* desarrollado en Python, inspirado en los clásicos del género. En este juego, explorarás mazmorras generadas proceduralmente, lutarás contra enemigos, recogerás objetos y mejorarás a tu personaje mientras intentas sobrevivir en un entorno hostil lleno de desafíos.

El juego utiliza la biblioteca [tcod](https://python-tcod.readthedocs.io/) para la creación de gráficos y manejo de eventos, ofreciendo una experiencia visual retro y mecánicas por turnos.

---

## 🎯 Funcionalidades principales

| Categoría | Descripción |
|-----------|-------------|
| **Generación procedural** | Cada partida es única gracias a la creación aleatoria de mapas |
| **Variedad de habitaciones** | Habitaciones rectangulares, circulares, en L y en T |
| **Habitaciones secretas** | Áreas ocultas que aparecen aleatoriamente |
| **Combate por turnos** | Lucha contra enemigos usando armas, hechizos y objetos |
| **Inventario** | Recoge, equipa y usa objetos (armas, armaduras, pociones) |
| **Subida de nivel** | Mejora tus habilidades al ganar experiencia |
| **Mouse tooltip** | Muestra el nombre de entidades al pasar el mouse |
| **Registro de mensajes** | Historial de eventos importantes del juego |

---

## ⌨️ Controles

### Movimiento
| Tecla | Acción |
|-------|--------|
| `↑, ↓, ←, →` | Mover al personaje |
| `w, a, s, d` | Mover al personaje (alternativo) |
| `Espacio` | Pasar el turno |

### Interacciones
| Tecla | Acción |
|-------|--------|
| `g` | Recoger objetos del suelo |
| `i` | Abrir/cerrar inventario |
| `f` | Soltar un objeto |
| `e` | Bajar por las escaleras |

### Otros
| Tecla | Acción |
|-------|--------|
| `Esc` | Salir del juego |
| `Enter` | Confirmar selección |
| `c` | Estadísticas del personaje |
| `h` | Historial de acciones |

---

## 👾 Enemigos

En **ROGUETHON**, te enfrentarás a una variedad de enemigos únicos:

- **Ratas:** Criaturas muy débiles que están en los primeros niveles de la mazmorra 
- **Orcos:** Enemigos básicos con ataques cuerpo a cuerpo
- **Trolls:** Criaturas fuertes con alta salud y poder de ataque
- **Goblins:** Enemigos rápidos que atacan a distancia

---

## 🧪 Objetos consumibles

| Objeto | Efecto |
|--------|--------|
| **Poción de salud** | Restaura 5 puntos de vida |
| **Poción de salud mayor** | Restaura 10 puntos de vida |
| **Pergamino de confusión** | Confunde al enemigo por varios turnos |
| **Pergamino de relámpago** | Daño al enemigo más cercano |
| **Pergamino de bola de fuego** | Daño en área a múltiples enemigos |
| **Pergamino defensivo** | Defensa temporal |
| **Pergamino invisible** | Invisibilidad temporal |
| **Pergamino de inmunidad** | Invulnerabilidad total temporal |

---

## 🍖 Sistema de hambre

El sistema de hambre añade un desafío de supervivencia al juego. Tu hambre disminuye con cada acción y afecta directamente tu capacidad de combate.

### Estados de hambre

| Estado | Rango | Efectos |
|--------|------|--------|
| **Satisfecho** | 1000-800 | Sin efectos negativos |
| **Hambriento** | 799-500 | -10% precisión de golpe |
| **Débil** | 499-200 | -25% precisión, -25% poder de ataque |
| **Moribundo** | 199-0 | 50% fallar, no puede actuar |

### Cómo funciona

- El jugador comienza con **1000 puntos de hambre** (satisfecho).
- Cada acción (moverse, atacar, usar objetos) reduce el hambre en **1 punto**.
- Si el hambre llega a **0**, el jugador **muere por inanición**.
- Los diferentes tipos de comida restauran cantidades variables de hambre.

### Tipos de comida

| Símbolo | Comida | Hambre restaurada | Efecto adicional |
|---------|-------|-------------------|-------------------|
| `*` | Manzana | +80 | — |
| `-` | Pan | +120 | — |
| `&` | Carne | +180 | — |
| `=` | Queso | +100 | +1 Defensa durante 3 turnos |
| `%` | Estofado | +250 | +2 Poder durante 5 turnos |
| `~` | Guiso misterioso | +150 | +2 Defensa durante 3 turnos |

---

## 🖼️ Imágenes del juego

![Captura 1](https://github.com/DaniPooh777/ROGUETHON/blob/main/assets/images/Imagen%20juego.png?raw=true)

![Captura 2](https://github.com/DaniPooh777/ROGUETHON/blob/main/assets/images/Imagen%20juego%202.png?raw=true)

![Captura 3](https://github.com/DaniPooh777/ROGUETHON/blob/main/assets/images/Imagen%20juego%203.png?raw=true)

![Captura 4](https://github.com/DaniPooh777/ROGUETHON/blob/main/assets/images/Imagen%20juego%204.png?raw=true)

---

## 🗂️ Estructura del proyecto

```
ROGUETHON/
├── main.py            # Punto de entrada
├── README.md          # Este archivo
├── .gitignore         # Archivos ignorados por Git
├── main.spec          # Configuración de PyInstaller
├── menu_background.png # Imagen de fondo del menú
├── savegame.sav       # Partida guardada
├── assets/
│   ├── fonts/
│   └── images/
├── build/
├── components/
│   ├── ai.py
│   ├── base_component.py
│   ├── consumable.py
│   ├── equipment.py
│   ├── equippable.py
│   ├── fighter.py
│   ├── inventory.py
│   └── level.py
├── core/
│   ├── engine.py
│   ├── exceptions.py
│   ├── game_map.py
│   ├── setup_game.py
│   └── tile_types.py
├── entities/
│   ├── entity.py
│   └── factories.py
├── saves/             # Partidas guardadas
├── systems/
│   ├── actions.py
│   ├── procgen.py
│   └── rendering.py
└── ui/
    ├── colors.py
    ├── equipment_types.py
    ├── input_handlers.py
    ├── message_log.py
    └── render_order.py
```

---

## 🚀 Cómo jugar

### Opción 1: descargar el ejecutable (sin instalar nada)

Cada versión publicada adjunta un `ROGUETHON.exe` listo para jugar en Windows:

1. Entrá a [Releases](https://github.com/DaniPooh777/ROGUETHON/releases).
2. Descargá `ROGUETHON.exe` de la última versión.
3. Ejecutalo. No hace falta tener Python instalado.

> [!NOTE]
> El ejecutable se compila automáticamente en cada tag de versión, en un runner Windows
> de GitHub Actions (`.github/workflows/release.yml`). PyInstaller no puede
> cross-compilar, por eso el build no corre en Linux. Windows puede avisar que el
> archivo no tiene firma digital: es esperable, el proyecto no está firmado.

### Opción 2: desde el código fuente

1. Asegúrate de tener Python 3.10 o superior instalado.
2. Descarga Git para poder clonar el código:
   [Pulsa aquí](https://git-scm.com/downloads/win)
3. Instala las dependencias necesarias en el Símbolo del Sistema ejecutando:
   ```bash
   pip install tcod
   ```
4. Clona el repositorio con:
   ```bash
   git clone https://github.com/DaniPooh777/ROGUETHON.git
   ```
5. Accede a la carpeta con:
   ```bash
   cd ROGUETHON
   ```
6. Ejecuta el juego con:
   ```bash
   python main.py
   ```

---

*¡Explora las mazmorras, mejora tu personaje y sobrevive al máximo de pisos que puedas!*
