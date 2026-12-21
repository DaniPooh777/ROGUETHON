# 📖 ROGUETHON — documentación

ROGUETHON es un roguelike por turnos en Python sobre `tcod` y `numpy`: mazmorras generadas
proceduralmente por pisos, combate cuerpo a cuerpo y a distancia, inventario, consumibles,
hambre y guardado local. Se juega como script (`python main.py`) o como `ROGUETHON.exe`
empaquetado con PyInstaller.

Toda la documentación está en español; los identificadores y el código, en inglés. Cada
documento declara en su front matter el código que describe (`sources`) y el commit en que se
verificó (`verified`).

## 🚀 Empezar acá

- [Setup local](operations/local-setup.md) — correr, testear y lintear el juego.
- [Glosario](glossary.md) — términos de dominio (actor, piso, hambre, FOV…).
- [Contexto del sistema (C4 nivel 1)](architecture/c4-context.md) → [Contenedores (C4 nivel 2)](architecture/c4-containers.md) → [Arquitectura de ROGUETHON](arquitectura.md) (recorrido del código con anclas `ruta:línea`).
- [Deployment](architecture/deployment.md) — cómo se publica el ejecutable.
- [Requisitos no funcionales](architecture/nfr.md).

## 🎯 Features

| Categoría | Descripción | Documentación |
|---|---|---|
| **Generación procedural** | Cada piso: salas (rectangular, circular, en L, en T), túneles, salas secretas y aparición de enemigos e ítems por piso | [procgen](features/procgen/README.md) |
| **Combate por turnos** | Ciclo de turnos, acciones, resolución cuerpo a cuerpo, muerte y subida de nivel | [combat](features/combat/README.md) |
| **Enemigos** | IA de enemigos: hostil, confundida, a distancia, mimética y dragón | [enemy-ai](features/enemy-ai/README.md) |
| **Inventario** | Recoger, soltar, equipar y desequipar ítems; inventario y ranuras | [inventory](features/inventory/README.md) |
| **Objetos consumibles** | Pociones, pergaminos y comida: curación, daño y efectos temporales | [consumables](features/consumables/README.md) |
| **Sistema de hambre** | Hambre del jugador: estados, penalizaciones y muerte por inanición | [hunger](features/hunger/README.md) |
| **Controles e interfaz** | Bucle principal, pantallas y handlers, menú principal, menú de debug, log de mensajes y renderizado | [ui](features/ui/README.md) |
| **Guardado y carga** | Guardado y carga v2 (`savegame.sav`, JSON + LZMA sin `pickle`), escritura atómica y errores | [savegame](features/savegame/README.md) |

## 🗂️ Decisiones

Todavía no hay ADRs registrados en `docs/adr/`. El plan vigente del guardado (formato v2, sin
`pickle`) vive en [`odd/tasks/savegame-v2.md`](../odd/tasks/savegame-v2.md).

## 🔐 Operación y seguridad

[Setup local](operations/local-setup.md) · [Deploy y rollback](operations/deploy-and-rollback.md) · [Configuración](operations/config.md) · [Catálogo de errores](operations/errors.md) · [Modelo de amenazas](security/threat-model.md) · [Clasificación de datos](security/data-classification.md) · [NFRs](architecture/nfr.md)

No hay documentos de autenticación (`auth.md`) ni runbooks: el juego es de un solo jugador,
local y sin red.

## 🔄 Cómo se mantiene al día

Cada documento lista el código que describe (`sources`) y el commit en que se verificó por
última vez (`verified`). Después de cambios de código, corré el chequeo del skill
(architecture-docs `check`) para ver qué quedó desactualizado, y `update` para ponerlo al día.
