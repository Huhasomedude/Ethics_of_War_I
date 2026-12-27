# models/

Every single model in Ethics of War is generated from a Blender Python script in `scripts/` and saved
directly into `models/` in all three formats: **`.blend`** (Blender source), **`.glb`** (packed binary
loaded by the game), and **`.gltf`** (+ `.bin`, readable JSON).

| Slot / Asset | Files (`.blend` / `.glb` / `.gltf`) | Script | Notes |
| --- | --- | --- | --- |
| **SiC Chassis Hands** | `fp_hands.*` + `fp_hands.rig.json` | `scripts/build_fp_hands.py` | **Digital-person Silicon Carbide chassis.** Faceted sintered SiC plates, titanium clevis hinges, elastomer grip pads, amber/cyan optical telemetry. 41 bones, **8,968 tris** (10× lighter than the old 92k SDF sculpt). |
| **1 · Huerfano .45** | `huerfano45.*` + combined `fp_huerfano45.glb/.gltf` | `scripts/build_huerfano45.py` + `build_fp_hands.py` | Asset Library P2 pistol with SiC hands BVH-wrapped onto the grip; 11 sockets, 8 clips/poses. |
| **2 · Cucharas Stoper** | `cucharas_stoper.*` | `scripts/build_s12_stoper.py` | Authentic Asset Library Walsen Arms Co. **S12 Stoper** (`a21` milestone) with dual through-bolts, vented shroud, walnut grip, feed-leg stock, 3 shells, `S12_Pump` & `S12_Trigger` clips. |
| **3 · Daisy Powerline 880-HV** | `powerline_880.*` | `scripts/build_powerline880.py` | **Custom modified high-pressure Powerline 880.** Monte Carlo walnut stock, brass-ringed plenum + copper bypass pipe, hooded ramp sight, scout optic, **live 0–10 analog pressure gauge** (`gauge_needle`), hinged fluted `pump_arm`, reciprocating `bolt` & visible lead `pellet`. |
| **4 · Trinchera Nailer** | `trinchera_nailer.*` | `scripts/build_arsenal_weapons.py` | Twin-cylinder pneumatic rail-spike carbine, left-side angled spike mag, reciprocating `bolt`. |
| **5 · La Veta Lamp** | `la_veta_lamp.*` | `scripts/build_arsenal_weapons.py` | Pressurised brass carbide tank, copper Tesla coils, spinning tungsten arc `rotor`. |
| **6 · Spanish Peaks Twins** | `spanish_peaks_twins.*` | `scripts/build_arsenal_weapons.py` | Dual counter-rotating 3-barrel rock-drill clusters (`barrel_l`, `barrel_r`), brass drum, heat vents. |
| **7 · Raton Thumper** | `raton_thumper.*` | `scripts/build_arsenal_weapons.py` | Revolving 6-chamber seismic `drum`, brass ladder quadrant sight, wide-bore mortar barrel. |
| **8 · Ring Auger** | `ring_auger.*` | `scripts/build_arsenal_weapons.py` | Open twin magnetic plasma rails with spinning tungsten saw-`ring` & return funnel. |
| **9 · Kuiper Lance** | `kuiper_lance.*` | `scripts/build_arsenal_weapons.py` | Triple glowing LN2 cryo vials, frosted radiator fins, spinning focus `lens`. |
| **0 · Vector State Ray** | `vector_state_ray.*` | `scripts/build_arsenal_weapons.py` | Massive 3-prong spacetime singularity launcher with floating `core` & counter-rotating `gyro_a`/`gyro_b` rings. |
| **Hollowed Townie** | `hollowed_townie.*` | `scripts/build_townie.py` + `townie_clips.py` | Asset Library P2 Townie with `EOW_GAME_LOD=1` optimization: **19 meshes → 3 merged skinned meshes**, **66,296 → 21,612 tris** (3.1× lighter), preserving all 25 bones, baked normals, and 8 clips. |

## Rebuilding

```bash
pip install bpy pillow scipy
models/scripts/build_all.sh          # fast web-sized game-LOD build
FULL=1 models/scripts/build_all.sh   # 2048 px studio bakes + Cycles previews
npm run build
```
