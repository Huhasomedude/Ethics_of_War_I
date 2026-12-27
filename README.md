# Ethics of War I: Solar System

Playable build on the **Ethics I Engine 0.2.0** featuring the digital-person **Silicon Carbide (SiC) Chassis** hand rigs, **all 10 Blender-authored weapons (keys 1–0)**, an optimized **Hollowed Townie**, a live **Performance Profiler (`P`)**, and Earth 1 of 15 (*Walsenburg: Main Street*).

```bash
npm install
npm run dev      # or: npm run build  ->  dist/index.html
```

## Controls
- `W A S D` move · `Shift` sprint · `Space` jump · `C` crouch / slide · Mouse aim
- `1–9, 0` or Mouse Wheel: select any of the **10 weapons** (`Q` previous weapon)
- `LMB`: fire · `R`: reload / load lead pellet · `RMB` or `E`: pump Powerline 880 / remote-detonate Thumper charges
- `P`: toggle live **Performance Profiler** (FPS, Sim ms vs Render ms vs GPU ms, stutters, draw calls, triangles)
- `Alt+Enter`: full screen · `Esc`: pause / options / dev mode

## Performance Audit & Fixes Applied
1. **Silicon Carbide Hands (`build_fp_hands.py`)**: replaced 91,812-tri voxel SDF hands with hard-surface faceted SiC ceramic plates & titanium hinges (**8,968 tris — 10.2× lighter**).
2. **Hollowed Townie Game LOD (`build_townie.py`)**: merged **19 skinned meshes → 3** (`townie_cloth`, `townie_skin`, `townie_details`) and decimated high-poly hair/teeth details (**66,296 → 21,612 tris — 3.1× lighter, 6.3× fewer draw calls**).
3. **Pre-warmed Townie Body Pool (`TownieSystem.ts`)**: 8 Townie rigs are instantiated once at load time and recycled, eliminating the 200–500 ms frame freeze that used to happen when opening doors mid-level.
4. **Townie Frustum/Distance Culling & Corpse Freeze**: Townies behind the camera or >58 m away pause animation and disable meshes; corpses freeze their 25-bone skeleton as soon as `Townie_Death` finishes.
5. **Static Shadow Map Coverage (`game.ts`)**: replaced Ethics I's `4096×4096` refocusing medium shadow map (which rebuilt every 16 m of walking!) with a crisp level-wide static shadow map (`distance: 120 m`), plus static material freezing (`material.freeze()`).
6. **Navigation & HUD (`walsenburg.ts`, `LevelDirector.ts`, `App.tsx`)**: NavGrid cell size increased `0.5 → 0.75 m` (55% fewer A* cells), enemy `repathIn` timers staggered on spawn, and HUD polling isolated inside `<PlayHud />` so `App` never re-renders during gameplay.
