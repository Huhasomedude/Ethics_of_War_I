/**
 * Earth 1/15 — Walsenburg: Main Street.
 *
 * A linear run north through four spaces joined by automatic doors:
 *   rail yard -> Main Street (+ alley with a hidden cache) -> the Black Diamond saloon -> No. 7 mine yard.
 * Geometry is plain engine `LevelDefinition` data; the `script` half is read by LevelDirector.
 */
import { vec3, type EnemySpawn, type LevelDefinition, type LevelPiece, type NavOptions, type Vec3 } from '../../../engine';
import { HOLLOWED_TOWNIE } from '../content';

export interface DoorDef {
  id: string;
  position: Vec3;
  /** Degrees; 0 = the doorway is crossed along Z. */
  yaw?: number;
  width: number;
  height: number;
  kind?: 'double' | 'secret';
  material?: string;
  /** Room whose enemies must all be down before it unlocks. */
  lock?: string;
  /** Room populated when the player first comes near. */
  opensRoom?: string;
  message?: string;
}
export interface RoomDef { id: string; objective: string; spawns: EnemySpawn[] }
export interface PickupDef { id: string; kind: 'health' | 'cache' | 'weapon'; position: Vec3; amount: number; weaponId?: string; message?: string }
export interface LevelScript {
  id: string;
  title: string;
  subtitle: string;
  level: LevelDefinition;
  nav: NavOptions;
  startRoom: string;
  rooms: RoomDef[];
  doors: DoorDef[];
  pickups: PickupDef[];
  exit: { position: Vec3; radius: number; requiresClear: string; objective: string };
}

const box = (name: string, material: string, x: number, y: number, z: number, sx: number, sy: number, sz: number, yaw = 0): LevelPiece =>
  ({ kind: 'box', name, material, position: vec3(x, y, z), size: vec3(sx, sy, sz), yaw });
const post = (name: string, material: string, x: number, y: number, z: number, radius: number, height: number, sides = 8, topRadius?: number): LevelPiece =>
  ({ kind: 'prism', name, material, position: vec3(x, y, z), sides, height, radius, topRadius });

/** A wall across X at `z` with a centred doorway. */
function gateWall(name: string, material: string, z: number, halfWidth: number, height: number, door = 3, doorHeight = 3.2): LevelPiece[] {
  const side = halfWidth - door / 2;
  return [
    box(`${name} west`, material, -(door / 2 + side / 2), 0, z, side, height, 0.6),
    box(`${name} east`, material, door / 2 + side / 2, 0, z, side, height, 0.6),
    box(`${name} lintel`, material, 0, doorHeight, z, door, height - doorHeight, 0.6),
  ];
}

const townie = (x: number, z: number, yaw = 180, patrol?: [number, number][], y = 0): EnemySpawn => ({
  enemy: HOLLOWED_TOWNIE,
  position: vec3(x, y, z),
  yaw,
  patrol: patrol?.map(([px, pz]) => vec3(px, y, pz)),
});

const pieces: LevelPiece[] = [
  // ---- ground and far horizon
  box('ground', 'dirt', -3, -1, 52, 46, 1, 116),
  box('main street', 'asphalt', 0, 0, 42.3, 8, 0.04, 35),
  post('West Spanish Peak', 'mountain', -95, -4, 290, 95, 92, 7, 5),
  post('East Spanish Peak', 'mountain', 40, -4, 320, 85, 74, 7, 6),
  post('foothills', 'mountainNear', -20, -4, 210, 120, 26, 9, 60),

  // ---- A: rail yard (z 0..24)
  box('yard south fence', 'fence', 0, 0, -1.3, 19.6, 4.4, 0.4),
  box('yard west wall', 'brick', -9.4, 0, 11.4, 0.8, 5, 26),
  box('yard east wall', 'brick', 9.4, 0, 11.4, 0.8, 5, 26),
  box('boxcar trucks', 'iron', -5.6, 0, 9, 2.1, 0.7, 8.4),
  box('boxcar', 'boxcar', -5.6, 0.7, 9, 2.9, 2.9, 9.4),
  box('rail west', 'iron', -6.35, 0, 11.5, 0.12, 0.12, 24),
  box('rail east', 'iron', -4.85, 0, 11.5, 0.12, 0.12, 24),
  box('crate a', 'crate', 4.2, 0, 8.2, 1.5, 1.5, 1.5, 12),
  box('crate b', 'crate', 5.7, 0, 9.4, 1.2, 1.1, 1.2, -20),
  box('crate c', 'crate', 4.4, 1.5, 8.3, 1.0, 1.0, 1.0, 30),
  box('ore cart', 'iron', 1.4, 0, 15.5, 1.3, 1.0, 2.2, 70),
  post('water barrel', 'barrel', 7.6, 0, 3.2, 0.45, 1.1, 10),
  post('yard lamp post', 'iron', -2.6, 0, 22.6, 0.09, 4.2),
  box('yard lamp', 'lamp', -2.6, 4.2, 22.6, 0.5, 0.3, 0.5),
  ...gateWall('town gate', 'brick', 24.3, 9, 5),

  // ---- B: Main Street (z 24.6..60), alley on the west side at z 40..44
  box('west facade south', 'brick', -7.6, 0, 32.3, 1.2, 7, 15.4),
  box('west facade north', 'adobe', -7.6, 0, 52, 1.2, 7.6, 16),
  box('east facade south', 'adobe', 7.6, 0, 33.3, 1.2, 6.4, 17.4),
  box('east facade north', 'brick', 7.6, 0, 51, 1.2, 7.2, 18),
  box('awning hardware', 'awning', -6.3, 3.0, 31, 1.6, 0.14, 6),
  box('awning grocer', 'awningRed', 6.3, 3.1, 49, 1.6, 0.14, 7),
  box('boardwalk west', 'boards', -6.3, 0, 32.3, 1.4, 0.18, 15.4),
  box('boardwalk east', 'boards', 6.3, 0, 42.3, 1.4, 0.18, 35),
  box('alley south wall', 'brick', -10.6, 0, 39.7, 4.8, 7, 0.6),
  box('alley north wall', 'adobe', -10.6, 0, 44.3, 4.8, 7.6, 0.6),
  box('alley end south', 'brick', -12.75, 0, 40.5, 0.5, 7, 1.0),
  box('alley end north', 'brick', -12.75, 0, 43.5, 0.5, 7, 1.0),
  box('alley end lintel', 'brick', -12.75, 2.6, 42, 0.5, 4.4, 2.0),
  box('alley crates', 'crate', -11.6, 0, 43.3, 1.2, 1.2, 1.2, 8),
  box('cache south wall', 'plaster', -15.2, 0, 39.7, 4.4, 3.4, 0.6),
  box('cache north wall', 'plaster', -15.2, 0, 44.3, 4.4, 3.4, 0.6),
  box('cache west wall', 'plaster', -17.6, 0, 42, 0.6, 3.4, 5.2),
  box('cache roof', 'ceiling', -15.5, 3.0, 42, 4.7, 0.4, 5.2),
  box('cache shelf', 'darkwood', -17.0, 0, 42, 0.5, 1.0, 2.4),
  box('truck bed', 'truck', 2.6, 0.45, 37, 2.1, 0.7, 4.6, 6),
  box('truck cab', 'truck', 2.42, 0.45, 34.1, 2.0, 1.6, 1.7, 6),
  box('truck axle', 'iron', 2.55, 0, 36, 1.7, 0.45, 5.4, 6),
  box('barricade a', 'boards', -2.6, 0, 46.6, 4.2, 1.15, 0.35, 14),
  box('barricade b', 'boards', 3.4, 0, 53.2, 3.6, 1.15, 0.35, -18),
  box('street crate', 'crate', -4.6, 0, 55.5, 1.3, 1.3, 1.3, 25),
  post('street lamp post a', 'iron', -5.4, 0, 38.2, 0.09, 4.4),
  box('street lamp a', 'lamp', -5.4, 4.4, 38.2, 0.5, 0.3, 0.5),
  post('street lamp post b', 'iron', 5.4, 0, 57, 0.09, 4.4),
  box('street lamp b', 'lamp', 5.4, 4.4, 57, 0.5, 0.3, 0.5),
  ...gateWall('saloon front', 'saloonFront', 60.3, 7, 7),

  // ---- C: the Black Diamond saloon (z 60.6..80), roofed
  box('saloon floor', 'floorboards', 0, 0, 70.3, 14, 0.06, 19.4),
  box('saloon west wall', 'plaster', -7.6, 0, 70.3, 1.2, 4.6, 19.4),
  box('saloon east wall', 'plaster', 7.6, 0, 70.3, 1.2, 4.6, 19.4),
  box('saloon ceiling', 'ceiling', 0, 4.6, 70.3, 16.4, 0.5, 20.6),
  box('bar', 'darkwood', 4.0, 0, 70, 0.9, 1.15, 9),
  box('back bar', 'darkwood', 6.6, 0, 70, 0.6, 2.6, 9.4),
  box('pillar a', 'darkwood', -2.4, 0, 66, 0.45, 4.6, 0.45),
  box('pillar b', 'darkwood', -2.4, 0, 74.4, 0.45, 4.6, 0.45),
  post('table a', 'darkwood', -4.8, 0, 64.4, 0.75, 0.8, 10),
  post('table b', 'darkwood', -0.4, 0, 69.8, 0.75, 0.8, 10),
  post('table c', 'darkwood', -5.0, 0, 71.2, 0.75, 0.8, 10),
  box('stage', 'boards', -4.2, 0, 77.4, 5.4, 0.5, 4.6),
  box('stage step', 'boards', -0.9, 0, 77.4, 1.0, 0.25, 2.4),
  box('piano', 'darkwood', -6.2, 0.5, 78.6, 1.4, 1.3, 0.7),
  ...gateWall('saloon back', 'plaster', 80.3, 10.4, 4.6),

  // ---- D: No. 7 mine yard (z 80.6..104)
  box('mine yard west wall', 'fence', -10.6, 0, 92.4, 0.5, 5, 24.2),
  box('mine yard east wall', 'brick', 10.6, 0, 92.4, 0.8, 5.5, 24.2),
  box('mine yard north wall', 'brick', 0, 0, 104.6, 22, 6, 0.8),
  box('loading dock', 'concrete', 5.4, 0, 96.4, 8.6, 1.2, 10),
  { kind: 'stairs', name: 'dock stairs', material: 'concrete', position: vec3(4.4, 0, 90.4), size: vec3(3, 1.2, 2), steps: 6 },
  box('dock crate a', 'crate', 8.2, 1.2, 99.5, 1.4, 1.4, 1.4, 15),
  box('dock crate b', 'crate', 6.2, 1.2, 93.2, 1.2, 1.0, 1.2, -10),
  box('ore cart yard', 'iron', -6.8, 0, 87.2, 1.3, 1.0, 2.2, 20),
  box('timber stack', 'boards', -1.6, 0, 90.6, 3.2, 0.9, 1.2, -8),
  box('headframe leg a', 'iron', -6.4, 0, 96.4, 0.35, 9, 0.35),
  box('headframe leg b', 'iron', -2.6, 0, 96.4, 0.35, 9, 0.35),
  box('headframe leg c', 'iron', -6.4, 0, 100.2, 0.35, 9, 0.35),
  box('headframe leg d', 'iron', -2.6, 0, 100.2, 0.35, 9, 0.35),
  box('headframe top', 'iron', -4.5, 9, 98.3, 4.6, 0.5, 4.6),
  box('sheave house', 'boxcar', -4.5, 9.5, 98.3, 2.2, 1.6, 2.2),
  box('cage pad', 'exit', -4.5, 0, 98.3, 2.6, 0.08, 2.6),
];

const level: LevelDefinition = {
  id: 'earth-01-main-street',
  name: 'Walsenburg: Main Street',
  killY: -20,
  environment: {
    skyZenith: '#232b4d',
    skyHorizon: '#e89a5c',
    fog: { start: 70, end: 420 },
    sun: { direction: vec3(-0.55, -0.42, 0.62), color: '#ffb884', intensity: 2.3 },
    ambient: { sky: '#93a3cf', ground: '#5c4a3e', intensity: 0.85 },
  },
  materials: {
    dirt: { color: '#6d5a44', surface: { metallic: 0, roughness: 0.96, relief: 'bumps', reliefSize: 2.4, reliefDepth: 0.5 } },
    asphalt: { color: '#48433f', surface: { metallic: 0, roughness: 0.9, relief: 'grain', reliefSize: 1.5 } },
    mountain: { color: '#3b3a55', pattern: 'solid' },
    mountainNear: { color: '#4a4152', pattern: 'solid' },
    brick: { color: '#7b4636', accent: '#4f2c22', surface: { metallic: 0, roughness: 0.88, relief: 'planks', reliefSize: 0.8, reliefDepth: 0.45 } },
    adobe: { color: '#b3916c', surface: { metallic: 0, roughness: 0.93, relief: 'grain', reliefSize: 2 } },
    fence: { color: '#6a5642', accent: '#3d3024', pattern: 'wood' },
    boards: { color: '#7c6247', accent: '#4a3826', pattern: 'wood' },
    darkwood: { color: '#4a3324', accent: '#2c1d14', pattern: 'wood', indoor: true },
    saloonFront: { color: '#5a3d2b', accent: '#2f2017', pattern: 'wood' },
    crate: { color: '#8a6c45', accent: '#4f3b22', pattern: 'wood' },
    barrel: { color: '#5b4a39', surface: { metallic: 0.2, roughness: 0.7, relief: 'planks', reliefSize: 0.5 } },
    iron: { color: '#4b4744', surface: { metallic: 0.9, roughness: 0.55, relief: 'brushed', reliefDepth: 0.4 } },
    boxcar: { color: '#6e2f25', surface: { metallic: 0.6, roughness: 0.7, relief: 'planks', reliefSize: 0.6 } },
    truck: { color: '#3f5a52', surface: { metallic: 0.7, roughness: 0.6, relief: 'grain' } },
    awning: { color: '#3d4d43' },
    awningRed: { color: '#7c2d27' },
    concrete: { color: '#8b8881', surface: { metallic: 0, roughness: 0.9, relief: 'grain', reliefSize: 1.2 } },
    lamp: { color: '#ffd79a', surface: { metallic: 0, roughness: 0.5, emission: '#ffb64d', emissionStrength: 2.4 } },
    floorboards: { color: '#6b513a', accent: '#3a2a1c', pattern: 'wood', indoor: true },
    plaster: { color: '#a08a70', indoor: true },
    ceiling: { color: '#3a3029', indoor: true },
    door: { color: '#59605c', surface: { metallic: 0.9, roughness: 0.42, relief: 'brushed', reliefDepth: 0.5 } },
    doorLocked: { color: '#5c2a24', surface: { metallic: 0.8, roughness: 0.5, relief: 'brushed', reliefDepth: 0.5, emission: '#ff2a12', emissionStrength: 0.16 } },
    exit: { color: '#d7c27a', surface: { metallic: 0.4, roughness: 0.4, emission: '#ffd257', emissionStrength: 1.6 } },
    pickupHealth: { color: '#7fe08a', surface: { metallic: 0.1, roughness: 0.35, emission: '#49f06a', emissionStrength: 1.8 } },
    pickupCache: { color: '#f0c860', surface: { metallic: 0.9, roughness: 0.3, emission: '#ffc233', emissionStrength: 1.4 } },
    townie: { color: '#7c2d27' },
  },
  spawns: [{ id: 'start', position: vec3(0, 0, 2.2), yaw: 0 }],
  pieces,
  decals: [
    { text: 'WALSENBURG', caption: 'THE CITY BUILT ON COAL', position: vec3(0, 4.15, 23.99), surface: 'wall', yaw: 0, height: 0.62, color: '#e8d9b8' },
    { text: 'THE BLACK DIAMOND', caption: 'SALOON  ·  COMPANY STORE', position: vec3(0, 4.6, 59.99), surface: 'wall', yaw: 0, height: 0.6, color: '#e2b24a' },
    { text: 'No. 7', caption: 'WALSEN COAL & COKE', position: vec3(0, 4.4, 104.19), surface: 'wall', yaw: 0, height: 0.9, color: '#d8d2c4' },
    { text: '117', position: vec3(-10.8, 0.02, 42), surface: 'floor', yaw: 270, height: 0.38, color: '#8f7a55' },
  ],
  lights: [
    { id: 'saloon front', kind: 'point', position: vec3(0, 2.9, 65), color: '#ffb46a', intensity: 10, range: 16 },
    { id: 'saloon back', kind: 'point', position: vec3(-1, 2.9, 75.5), color: '#ff9c5a', intensity: 10, range: 16 },
    { id: 'cache lamp', kind: 'point', position: vec3(-15.4, 2.3, 42), color: '#ffc46a', intensity: 6, range: 8 },
  ],
};

export const walsenburg: LevelScript = {
  id: 'earth-01',
  title: 'WALSENBURG: MAIN STREET',
  subtitle: 'Earth · 1 of 15',
  level,
  // 0.75 m cells cut A* graph size by >55% vs 0.5 m with identical doorway clearance
  nav: { min: vec3(-18, -1, -1), max: vec3(11, 3.0, 104), cellSize: 0.75 },
  startRoom: 'yard',
  rooms: [
    { id: 'yard', objective: 'Get through the town gate', spawns: [townie(-1.5, 17.5, 0), townie(3.4, 20.6, 200, [[3.4, 20.6], [-3, 21], [-3, 13.5], [3.4, 13.5]])] },
    {
      id: 'street', objective: 'Push up Main Street to the Black Diamond',
      spawns: [townie(-3.2, 31.5, 180, [[-3.2, 31.5], [-3.2, 40], [0.2, 40], [0.2, 31.5]]), townie(4.6, 44.5, 200), townie(-1.6, 51.4, 160, [[-1.6, 51.4], [1.8, 57], [-3.6, 57.4]]), townie(1.2, 57.6, 180), townie(-10.4, 42.2, 90)],
    },
    {
      id: 'saloon', objective: 'Clear the saloon — the back door is sealed until it is quiet',
      spawns: [townie(5.3, 67.6, 200), townie(-4.4, 66.4, 150), townie(-4.4, 77.4, 170, undefined, 0.5), townie(0.6, 75.2, 180, [[0.6, 75.2], [1.8, 64.5], [-1.2, 68]]), townie(-1.2, 71.6, 190)],
    },
    {
      id: 'mineyard', objective: 'Cut a path to the No. 7 headframe',
      spawns: [townie(-6.4, 88.6, 170), townie(-0.8, 94.2, 180, [[-0.8, 94.2], [-7.6, 93], [-8, 101.4], [-0.6, 101.6]]), townie(6.2, 95.6, 190, undefined, 1.2), townie(3.6, 99.8, 200, undefined, 1.2), townie(-8.2, 100.6, 150)],
    },
  ],
  doors: [
    { id: 'gate', position: vec3(0, 0, 24.3), width: 3, height: 3.2, opensRoom: 'street' },
    { id: 'saloon-front', position: vec3(0, 0, 60.3), width: 3, height: 3.2, opensRoom: 'saloon' },
    { id: 'saloon-back', position: vec3(0, 0, 80.3), width: 3, height: 3.2, lock: 'saloon', opensRoom: 'mineyard' },
    {
      id: 'cache-wall', kind: 'secret', position: vec3(-12.75, 0, 42), yaw: 90, width: 2, height: 2.6, material: 'brick',
      message: 'SECRET — Tally cache 117. A note inside: "Powerline locker moved. Ask at the Locker Room, behind the wall."',
    },
  ],
  pickups: [
    { id: 'yard-tonic', kind: 'health', position: vec3(6.6, 0, 20.4), amount: 20 },
    { id: 'alley-tonic', kind: 'health', position: vec3(-9.2, 0, 41.2), amount: 20 },
    { id: 'cache', kind: 'cache', position: vec3(-15.4, 0, 42), amount: 60, weaponId: 'powerline-880', message: 'Tally 117 Cache — Max health 150 + Daisy Powerline 880-HV!' },
    { id: 'bar-stoper', kind: 'weapon', position: vec3(5.2, 0, 68.0), amount: 12, weaponId: 'cucharas-stoper', message: 'Behind the bar — Walsen Arms S12 Cucharas Stoper!' },
    { id: 'bar-tonic', kind: 'health', position: vec3(5.4, 0, 73.4), amount: 25 },
    { id: 'stage-tonic', kind: 'health', position: vec3(-5.6, 0.5, 76.6), amount: 25 },
    { id: 'dock-vector', kind: 'weapon', position: vec3(7.0, 1.2, 94.0), amount: 3, weaponId: 'vector-state-ray', message: 'No. 7 Prototype Crate — Vector State Ray (3 spacetime charges)!' },
    { id: 'dock-tonic', kind: 'health', position: vec3(8.4, 1.2, 96.6), amount: 25 },
  ],
  exit: { position: vec3(-4.5, 0, 98.3), radius: 1.5, requiresClear: 'mineyard', objective: 'Ride the cage down the No. 7 shaft' },
};
