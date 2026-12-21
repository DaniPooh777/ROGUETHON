---
title: Interfaz y controles — flujos
owner: TBD
sources:
  - main.py
  - ui/input_handlers.py
  - core/setup_game.py
  - core/engine.py
  - core/game_map.py
  - core/savegame.py
  - systems/rendering.py
verified: 9ee2409
status: current
---

# ⌨️ Interfaz y controles — flujos

## ⌨️ 1. Evento de tecla -> handler -> Action -> turno

Cada tecla pasa por el bucle de `main.py`, se despacha al handler activo y, si
produce una `Action` válida, `MainGameEventHandler.handle_action` ejecuta el
turno completo (`ui/input_handlers.py:790-811`). El detalle de combate
enemigo-a-jugador y daño está en [combat](../combat/README.md).

```mermaid
sequenceDiagram
    autonumber
    actor P as Jugador
    participant M as main() event loop
    participant H as MainGameEventHandler
    participant A as Action (BumpAction, WaitAction, ...)
    participant E as Engine
    participant L as MessageLog
    P->>M: tecla (tcod.event.KeyDown)
    M->>H: handle_events(event)
    H->>H: ev_keydown -> Action o handler
    H->>A: perform()
    alt Impossible
        A-->>L: add_message(str(exc), color.impossible)
        H-->>M: False (sin turno)
    else acción ejecutada
        A-->>H: OK
        H->>E: fighter.on_turn_end() + hunger.on_turn_end()
        H->>E: handle_enemy_turns()
        H->>E: update_fov() + update_visited_rooms() + increment_turn()
        H-->>M: True -> MainGameEventHandler
    end
```

- La creación de la acción ocurre en `MainGameEventHandler.ev_keydown`
  (`ui/input_handlers.py:813-875`): movimiento (`MOVE_KEYS`, `:41-51`),
  esperar (espacio, `:53-56`), recoger (`g`, `:845-847`).
- `handle_action` atrapa `exceptions.Impossible` y lo convierte en mensaje gris
  sin consumir el turno (`ui/input_handlers.py:797-799`).
- Si la acción mató al jugador o llenó la barra de nivel, el handler que
  continúa no es `MainGameEventHandler` sino `GameOverEventHandler` o
  `LevelUpEventHandler` (`ui/input_handlers.py:152-158`).

## ⌨️ 2. Frame de render (on_render -> present)

El bucle dibuja y presenta en cada iteración antes de esperar eventos
(`main.py:68-70`): limpia consola, pide `on_render` al handler activo, y
`context.present` muestra el frame. Solo los handlers con motor delegan en
`Engine.render`; los demás dibujan su propia pantalla.

```mermaid
sequenceDiagram
    autonumber
    participant M as main() event loop
    participant H as handler activo
    participant E as Engine.render
    participant GM as GameMap.render
    participant R as systems/rendering.py
    participant C as contexto tcod
    M->>M: root_console.clear()
    M->>H: on_render(root_console)
    H->>E: engine.render(console)
    E->>GM: render(console) — tiles y entidades por render_order
    E->>E: message_log.render(x=21, y=45, w=34, h=5)
    E->>R: render_bar (HP, y=45) y render_xp_bar (y=46)
    E->>R: render_dungeon_level (0,48) + render_status_effects (55,44)
    E->>R: render_names_at_mouse_location (55,49)
    M->>C: context.present(root_console)
```

- El orden Z de entidades lo decide `RenderOrder` al ordenar en
  `GameMap.render` (`core/game_map.py:127-135`); solo se dibujan entidades en
  tiles visibles (`core/game_map.py:132-136`).
- Las pantallas modales (inventario, debug, Game Over, popup) llaman primero a
  `super().on_render(console)` para que el fondo sea el juego, y luego dibujan
  su marco encima (p. ej. `ui/input_handlers.py:718-721`,
  `ui/debug_menu.py:85-87`); `PopupMessage` atenúa los colores del fondo
  (`ui/input_handlers.py:117-119`).

## ⌨️ 3. Nueva partida desde el menú principal (N)

```mermaid
sequenceDiagram
    autonumber
    actor P as Jugador
    participant MM as MainMenu
    participant NG as new_game (setup_game.py:49-95)
    participant N as get_player_name (setup_game.py:107-205)
    participant E as Engine
    P->>MM: tecla N
    MM->>MM: fade_to_black (setup_game.py:208-221)
    MM->>NG: new_game(context, console)
    NG->>E: Engine + GameWorld.generate_floor() + update_fov()
    NG->>NG: daga y armadura de cuero equipadas
    MM->>N: get_player_name (si last_player_name es None)
    N-->>MM: nombre (default "Link" si vacío, setup_game.py:169-172)
    MM->>E: player.name = nombre + mensaje de bienvenida
    MM->>MM: fade_to_black + render + present + sleep(1.5s)
    MM-->>P: MainGameEventHandler (setup_game.py:361-368)
```

- La pantalla de nombre es un bucle propio con `tcod.event.get()`, cursor
  parpadeante y fade de salida (`core/setup_game.py:130-205`).
- El fade a negro copia los colores de la consola y los oscurece en 10 pasos
  (`core/setup_game.py:208-221`).

## ⌨️ 4. Continuar partida desde el menú principal (C) — rutas de error

La carga delega en `core.savegame.load`; cualquier problema de decodificación
se convierte en `SaveError` (`core/savegame.py:66`, `:427-470`), que cae en la
ruta genérica del menú y termina en un `PopupMessage` sobre el propio menú.

```mermaid
sequenceDiagram
    autonumber
    actor P as Jugador
    participant MM as MainMenu
    participant SG as savegame.load (savegame.py:684-690)
    participant PM as PopupMessage
    P->>MM: tecla C
    MM->>SG: load_game(paths.save_game_path(), ...)
    alt archivo no existe
        SG-->>MM: FileNotFoundError
        MM->>PM: PopupMessage(self, "No hay una anterior partida guardada.")
    else formato o contenido inválido
        SG--xMM: SaveError (savegame.py:66, 335-519)
        MM->>MM: traceback.print_exc()
        MM->>PM: PopupMessage(self, "No se ha podido cargar el archivo guardado:\n{exc}")
    else carga exitosa
        SG-->>MM: Engine reconstruido
        MM-->>P: MainGameEventHandler(engine)
    end
    P->>PM: cualquier tecla
    PM-->>MM: regresa al menú (input_handlers.py:124-126)
```

El menú principal no captura `SaveError` por nombre: el `except Exception`
genérico (`core/setup_game.py:322-329`) lo cubre. Ver el formato v2 en
[savegame](../savegame/README.md).

## ⌨️ 5. Muerte del jugador -> Game Over

La muerte no se detecta en el golpe sino al terminar de procesar la acción del
jugador: `EventHandler.handle_events` revisa `player.is_alive` después de
`handle_action` (`ui/input_handlers.py:147-160`).

```mermaid
sequenceDiagram
    autonumber
    actor P as Jugador
    participant H as MainGameEventHandler
    participant E as Engine
    participant GO as GameOverEventHandler
    P->>H: acción (moverse contra enemigo, etc.)
    H->>E: handle_action -> perform() (turno completo)
    E-->>H: player.is_alive == False
    H-->>P: GameOverEventHandler (input_handlers.py:153-155)
    P->>GO: elige opción
    alt N
        GO->>GO: new_game + conserva player.name (input_handlers.py:903-915)
        GO-->>P: MainGameEventHandler nuevo
    else B
        GO-->>P: MainMenu (input_handlers.py:917-921)
    else Q
        GO->>GO: raise QuitWithoutSaving (input_handlers.py:923-925)
    end
```

- La pantalla Game Over dibuja el fondo del juego y un marco con las tres
  opciones (`ui/input_handlers.py:879-899`).
- `QuitWithoutSaving` sale del bucle exterior de `main()` sin guardar
  (`main.py:108-109`); la excepción se define en `core/exceptions.py`.

## ⚠️ Rutas de fallo y salidas

- **Salida por ventana cerrada**: `tcod.event.Quit` guarda si el jugador está
  vivo y sale con `SystemExit` (`main.py:84-89`); `ev_quit` de los handlers con
  motor hace lo propio (`ui/input_handlers.py:88-96`).
- **Excepción en un evento**: el bucle la imprime y la registra en el
  `message_log` en rojo, y el juego sigue (`main.py:103-107`).
- **Guardado en Escape hacia el menú**: el bucle principal guarda antes de
  reemplazar el handler por `MainMenu` (`main.py:92-101`).
