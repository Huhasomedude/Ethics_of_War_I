/**
 * Game content as data: all 10 playable weapons (keys 1–0), sound synthesis
 * definitions, the Hollowed Townie, and the Solar System campaign map.
 */
import type { EnemyDefinition, FireSpec, ProjectileSpec, SoundDefinition, WeaponDefinition } from '../../engine';
import type { WeaponId } from './assets';

const noise = (frequency: number, endFrequency: number, seconds: number, volume: number): SoundDefinition => ({ wave: 'noise', frequency, endFrequency, seconds, volume });
const tone = (wave: SoundDefinition['wave'], frequency: number, endFrequency: number, seconds: number, volume: number): SoundDefinition => ({ wave, frequency, endFrequency, seconds, volume });

export const SOUNDS = {
  shotBody: tone('sine', 150, 42, 0.17, 0.72),
  shell: tone('triangle', 2600, 3400, 0.05, 0.12),
  doorOpen: noise(420, 140, 0.45, 0.35),
  doorLocked: tone('square', 180, 120, 0.12, 0.25),
  secret: tone('triangle', 520, 1040, 0.5, 0.4),
  pickup: tone('sine', 660, 990, 0.18, 0.35),
  groan: tone('sawtooth', 96, 58, 0.55, 0.3),
  hurt: tone('sawtooth', 150, 70, 0.2, 0.3),
  death: noise(300, 60, 0.6, 0.35),
  playerHurt: tone('square', 110, 60, 0.18, 0.4),
  magOut: tone('square', 420, 300, 0.05, 0.22),
  magIn: tone('square', 300, 520, 0.07, 0.3),
  exit: tone('sine', 220, 880, 0.9, 0.4),
  // Weapon-specific cues
  stoperBoom: tone('sine', 120, 28, 0.32, 0.95),
  stoperPump: noise(1400, 520, 0.22, 0.32),
  powerlineBoltOpen: tone('square', 680, 420, 0.09, 0.25),
  powerlinePelletIn: tone('triangle', 920, 1280, 0.08, 0.24),
  powerlineBoltClose: tone('square', 460, 760, 0.10, 0.28),
  powerlineDry: tone('square', 960, 620, 0.04, 0.20),
  powerlineCrack: noise(4200, 280, 0.34, 0.85),
  powerlineBoom: tone('sine', 220, 36, 0.28, 0.85),
  nailFire: tone('triangle', 1400, 380, 0.06, 0.40),
  arcZap: tone('sawtooth', 1100, 340, 0.11, 0.42),
  arcVent: noise(2800, 900, 0.55, 0.35),
  twinsShot: noise(1900, 260, 0.09, 0.48),
  thumperLaunch: tone('sine', 180, 68, 0.22, 0.65),
  thumperDetonate: noise(680, 65, 0.55, 0.92),
  ringLaunch: tone('sawtooth', 520, 1650, 0.16, 0.45),
  ringBounce: tone('triangle', 1800, 1100, 0.08, 0.28),
  ringCatch: tone('sine', 780, 1480, 0.12, 0.38),
  cryoBeam: noise(3600, 2100, 0.12, 0.24),
  cryoFreeze: tone('sine', 1600, 2800, 0.22, 0.35),
  cryoShatter: noise(4800, 1200, 0.30, 0.65),
  vectorCharge: tone('sawtooth', 75, 420, 0.45, 0.55),
  vectorBeam: tone('sawtooth', 110, 48, 1.4, 0.78),
  vectorImplode: noise(900, 45, 0.85, 0.95),
} satisfies Record<string, SoundDefinition>;

export const pumpSound = (pumpCount: number): SoundDefinition => ({
  wave: 'noise',
  frequency: 650 + pumpCount * 220,
  endFrequency: 1200 + pumpCount * 260,
  seconds: 0.16,
  volume: 0.26 + pumpCount * 0.02,
});

// ------------------------------------------------------------------ 10 playable WeaponDefinitions (keys 1-0)

/** 1. Huerfano .45 — infinite reserve sidearm. */
export const HUERFANO_45: WeaponDefinition = {
  id: 'huerfano-45',
  name: 'Huerfano .45',
  ammo: { magazine: 7, reserve: Number.POSITIVE_INFINITY, reloadSeconds: 1.9 },
  drawSeconds: 0.45,
  primary: {
    fire: { behaviour: 'hitscan', damage: 34, range: 140, impulse: 70, falloff: { start: 28, end: 90, minimum: 0.55 } } as WeaponDefinition['primary']['fire'],
    trigger: 'single',
    rate: 340,
    spread: { degrees: 0.2, perShot: 0.9, max: 4.0, recovery: 9, moving: 0.8, crouched: 0.6 },
    recoil: { pitch: 1.4, yaw: 0.4, recovery: 10 },
    effects: {
      color: '#ffd9a0',
      impactColor: '#ffcf8a',
      sounds: { fire: noise(3200, 420, 0.2, 0.58), impact: noise(900, 200, 0.07, 0.2), empty: tone('square', 900, 700, 0.04, 0.15) },
    },
  },
};

/** 2. Cucharas Stoper — single-barrel 12-gauge Walsen Arms S12 shotgun. */
export const CUCHARAS_STOPER: WeaponDefinition = {
  id: 'cucharas-stoper',
  name: 'Cucharas Stoper',
  ammo: { magazine: 1, reserve: 36, reloadSeconds: 0.82 },
  drawSeconds: 0.38,
  primary: {
    fire: {
      behaviour: 'hitscan',
      damage: 16,
      pellets: 10,
      range: 55,
      impulse: 150,
      falloff: { start: 10, end: 36, minimum: 0.28 },
    } as WeaponDefinition['primary']['fire'],
    trigger: 'single',
    rate: 72,
    spread: { degrees: 5.2, perShot: 1.2, max: 7.5, recovery: 12, moving: 1.0, crouched: 0.7 },
    recoil: { pitch: 5.2, yaw: 1.1, recovery: 8.5 },
    effects: {
      color: '#ffb96b',
      impactColor: '#ff9648',
      sounds: { fire: noise(1150, 140, 0.32, 0.82), impact: noise(750, 180, 0.09, 0.22), reload: SOUNDS.stoperPump, empty: tone('square', 700, 500, 0.05, 0.16) },
    },
  },
};

/** 3. Daisy Powerline 880-HV — manual 5 s pellet load + 3–10 pumps pneumatic rifle.
 * Firing, pumping, and the 5-second lead pellet load are driven by ArsenalSystem (`powerline` behaviour). */
export const POWERLINE_880: WeaponDefinition = {
  id: 'powerline-880',
  name: 'Daisy Powerline 880',
  // Managed directly by ArsenalSystem so the 5 s breech load + 3–10 manual pumps work authentically.
  drawSeconds: 0.42,
  primary: {
    fire: { behaviour: 'powerline' } as FireSpec,
    trigger: 'single',
    rate: 120,
    recoil: { pitch: 0.5, yaw: 0.1, recovery: 9 },
    effects: { color: '#ffffff', impactColor: '#ffd48a' },
  },
};

/** 4. Trinchera Nailer — pneumatic rail-spike automatic carbine. */
const railSpike: ProjectileSpec = {
  behaviour: 'projectile',
  speed: 58,
  gravity: 1.4,
  radius: 0.06,
  lifetime: 3.5,
  damage: 18,
  damageType: 'spike',
};

export const TRINCHERA_NAILER: WeaponDefinition = {
  id: 'trinchera-nailer',
  name: 'Trinchera Nailer',
  ammo: { magazine: 40, reserve: 200, reloadSeconds: 1.5 },
  drawSeconds: 0.35,
  primary: {
    fire: railSpike,
    trigger: 'automatic',
    rate: 660,
    spread: { degrees: 0.8, perShot: 0.22, max: 3.2, recovery: 12, moving: 0.9, crouched: 0.6 },
    recoil: { pitch: 0.55, yaw: 0.28, recovery: 14 },
    effects: {
      color: '#ffbe55',
      impactColor: '#ff9d3c',
      sounds: { fire: SOUNDS.nailFire, impact: tone('triangle', 1900, 900, 0.05, 0.18), reload: SOUNDS.magIn, empty: tone('square', 850, 620, 0.04, 0.15) },
    },
  },
};

/** 5. La Veta Lamp — carbide arc thrower; chains lightning between nearby enemies & builds heat. */
export const LA_VETA_LAMP: WeaponDefinition = {
  id: 'la-veta-lamp',
  name: 'La Veta Lamp',
  ammo: { magazine: 60, reserve: 180, reloadSeconds: 1.6 },
  drawSeconds: 0.35,
  primary: {
    fire: { behaviour: 'chain-arc' } as FireSpec,
    trigger: 'automatic',
    rate: 520,
    recoil: { pitch: 0.25, yaw: 0.2, recovery: 14 },
    effects: { color: '#58dcff', impactColor: '#98f2ff', sounds: { reload: SOUNDS.arcVent } },
  },
};

/** 6. Spanish Peaks Twins — dual rotary rock-drill autocannon; spins up, twin streams drift with heat. */
export const SPANISH_PEAKS_TWINS: WeaponDefinition = {
  id: 'spanish-peaks-twins',
  name: 'Spanish Peaks Twins',
  ammo: { magazine: 120, reserve: 360, reloadSeconds: 2.1 },
  drawSeconds: 0.5,
  primary: {
    fire: { behaviour: 'twins' } as FireSpec,
    trigger: 'automatic',
    rate: 840,
    recoil: { pitch: 0.6, yaw: 0.45, recovery: 12 },
    effects: { color: '#ff8a3d', impactColor: '#ffaa55', sounds: { reload: SOUNDS.stoperPump } },
  },
};

/** 7. Raton Thumper — seismic charge lobber; charges bounce, RMB remote detonates all active charges. */
const seismicCharge: ProjectileSpec = {
  behaviour: 'projectile',
  speed: 22,
  gravity: 16,
  radius: 0.15,
  lifetime: 3.0,
  damage: 55,
  damageType: 'explosive',
  bounces: 3,
  restitution: 0.48,
  splash: { radius: 5.2, damage: 115, damageType: 'explosive', hurtsOwner: false, impulse: 180 },
};

export const RATON_THUMPER: WeaponDefinition = {
  id: 'raton-thumper',
  name: 'Raton Thumper',
  ammo: { magazine: 6, reserve: 30, reloadSeconds: 1.9 },
  drawSeconds: 0.42,
  primary: {
    fire: seismicCharge,
    trigger: 'single',
    rate: 95,
    recoil: { pitch: 3.2, yaw: 0.5, recovery: 8 },
    effects: {
      color: '#ff9632',
      impactColor: '#ff6420',
      sounds: { fire: SOUNDS.thumperLaunch, impact: SOUNDS.thumperDetonate, reload: SOUNDS.stoperPump },
    },
  },
};

/** 8. Ring Auger — magnetised saw-ring launcher; rings ricochet and return so catching them refunds ammo. */
export const RING_AUGER: WeaponDefinition = {
  id: 'ring-auger',
  name: 'Ring Auger',
  ammo: { magazine: 5, reserve: 15, reloadSeconds: 1.2 },
  drawSeconds: 0.36,
  primary: {
    fire: { behaviour: 'saw-ring' } as FireSpec,
    trigger: 'single',
    rate: 130,
    recoil: { pitch: 1.6, yaw: 0.3, recovery: 10 },
    effects: { color: '#ffaa22', impactColor: '#ffd468' },
  },
};

/** 9. Kuiper Lance — sustained cryo beam; freezes targets solid so any weapon shatters them for 2.5x damage. */
export const KUIPER_LANCE: WeaponDefinition = {
  id: 'kuiper-lance',
  name: 'Kuiper Lance',
  ammo: { magazine: 80, reserve: 240, reloadSeconds: 1.7 },
  drawSeconds: 0.4,
  primary: {
    fire: { behaviour: 'cryo-beam' } as FireSpec,
    trigger: 'automatic',
    rate: 600,
    recoil: { pitch: 0.12, yaw: 0.08, recovery: 16 },
    effects: { color: '#58f0ff', impactColor: '#b0f8ff' },
  },
};

/** 0. Vector State Ray — spacetime-warping singularity superweapon; drags enemies inward, 3 charges. */
export const VECTOR_STATE_RAY: WeaponDefinition = {
  id: 'vector-state-ray',
  name: 'Vector State Ray',
  ammo: { magazine: 3, reserve: 0, reloadSeconds: 2.0 },
  drawSeconds: 0.55,
  primary: {
    fire: { behaviour: 'vector-ray' } as FireSpec,
    trigger: 'single',
    rate: 28,
    recoil: { pitch: 5.5, yaw: 0.6, recovery: 5.5 },
    effects: { color: '#b45cff', impactColor: '#ffd868' },
  },
};

export const LOADOUT: readonly WeaponDefinition[] = [
  HUERFANO_45,
  CUCHARAS_STOPER,
  POWERLINE_880,
  TRINCHERA_NAILER,
  LA_VETA_LAMP,
  SPANISH_PEAKS_TWINS,
  RATON_THUMPER,
  RING_AUGER,
  KUIPER_LANCE,
  VECTOR_STATE_RAY,
];

export const WEAPON_SLOT_KEYS = ['1', '2', '3', '4', '5', '6', '7', '8', '9', '0'] as const;

// ------------------------------------------------------------------ Hollowed Townie
export const TOWNIE_ATTACK_SECONDS = 1.933;
const haul: WeaponDefinition = {
  id: 'townie-haul',
  name: 'Overarm haul',
  primary: {
    fire: { behaviour: 'melee', damage: 17, range: 2.2, arc: 110 } as WeaponDefinition['primary']['fire'],
    trigger: 'single',
    rate: 60 / TOWNIE_ATTACK_SECONDS,
    windup: 0.78,
    effects: { impactColor: '#b3261e', sounds: { fire: noise(700, 180, 0.22, 0.3), impact: tone('triangle', 150, 45, 0.2, 0.8) } },
  },
};

export const HOLLOWED_TOWNIE: EnemyDefinition = {
  id: 'hollowed-townie',
  name: 'Hollowed Townie',
  health: 70,
  movement: { maxSpeed: 2.7 },
  perception: { range: 22, fov: 140, reaction: 0.3, memory: 7 },
  attack: { weapon: haul, range: 1.75 },
  searchTime: 5,
  appearance: { body: 'townie', visor: 'townie' },
};

// ------------------------------------------------------------------ Arsenal catalog (all 10 built!)
export interface ArsenalEntry {
  id: WeaponId;
  slot: string;
  name: string;
  role: string;
  mechanics: string;
  found: string;
  built: boolean;
}

export const ARSENAL: readonly ArsenalEntry[] = [
  { id: 'huerfano-45',         slot: '1', name: 'Huerfano .45',        role: 'Sidearm',     mechanics: 'Rotating-barrel Walsen Arms .45. Seven rounds, bottomless reserve. Headshots deal 2.2× damage.', found: 'Issued — Earth 1', built: true },
  { id: 'cucharas-stoper',     slot: '2', name: 'Cucharas Stoper',     role: 'Shotgun',     mechanics: 'Walsen S12 single-barrel shotgun. Ten heavy pellets per shell, devastating up close, rapid pump-cycle.', found: 'Earth 3 · Saloon bar', built: true },
  { id: 'powerline-880',       slot: '3', name: 'Daisy Powerline 880', role: 'Air rifle',   mechanics: 'Load a lead pellet (5.0 s on R), then pump with RMB/E: 3 pumps = 30%, +10%/pump, 10 pumps = 100% piercing one-shot.', found: 'Saturn 7 · secret wall, Earth 13', built: true },
  { id: 'trinchera-nailer',    slot: '4', name: 'Trinchera Nailer',    role: 'Automatic',   mechanics: 'Twin-cylinder pneumatic rail-spike carbine. Rapid ballistic spikes at 660 RPM.', found: 'Earth 9', built: true },
  { id: 'la-veta-lamp',        slot: '5', name: 'La Veta Lamp',        role: 'Arc thrower', mechanics: 'Carbide arc thrower. Chains lightning across up to 3 nearby enemies; vents steam if overheated.', found: 'Mars 4', built: true },
  { id: 'spanish-peaks-twins', slot: '6', name: 'Spanish Peaks Twins', role: 'Rotary',      mechanics: 'Twin 3-barrel rock-drill autocannon. Spins up fast; twin streams widen as barrels heat.', found: 'Mars 12', built: true },
  { id: 'raton-thumper',       slot: '7', name: 'Raton Thumper',       role: 'Explosive',   mechanics: 'Revolving 6-drum seismic lobber. Bouncing charges; press RMB anytime to remote-detonate all active charges.', found: 'Jupiter 6', built: true },
  { id: 'ring-auger',          slot: '8', name: 'Ring Auger',          role: 'Ricochet',    mechanics: 'Launches magnetised tungsten saw-rings that bounce off walls and return — catch returning rings to refund ammo.', found: 'Saturn 11', built: true },
  { id: 'kuiper-lance',        slot: '9', name: 'Kuiper Lance',        role: 'Cryo beam',   mechanics: 'Liquid-nitrogen cryo lance. Freezes targets solid in ice; frozen enemies shatter for 2.5× damage.', found: 'Neptune 8', built: true },
  { id: 'vector-state-ray',    slot: '0', name: 'Vector State Ray',    role: 'Superweapon', mechanics: 'Spacetime singularity laser. Warps time & space, drags enemies into the beam and implodes them. 3 charges.', found: 'Pluto 10 · No. 7 dock', built: true },
];

// ------------------------------------------------------------------ campaign planets
export interface PlanetInfo {
  id: string;
  name: string;
  orbit: number;
  size: number;
  spin: number;
  kind: 'rock' | 'earth' | 'gas' | 'ice' | 'moon' | 'dwarf';
  colors: [string, string, string];
  rings?: boolean;
  parent?: string;
  campaign: 'main' | 'optional' | 'none';
  levels: number;
  tagline: string;
  world: string;
  story: string;
  boss: string;
  requires?: string;
  levelNames?: string[];
}

export const PLANETS: readonly PlanetInfo[] = [
  {
    id: 'mercury', name: 'Mercury', orbit: -23, size: 0.55, spin: 0.2, kind: 'rock', colors: ['#8c8580', '#5f5a57', '#b5aca4'], campaign: 'none', levels: 0,
    tagline: 'Not on the route', world: 'Scorched rock, 88-day year, no atmosphere worth the name.',
    story: 'Sunward of the war. The relay chain runs outward from Earth, so nothing has been heard from Mercury — which is either good news or the other kind.', boss: '—',
  },
  {
    id: 'venus', name: 'Venus', orbit: -17, size: 0.9, spin: 0.12, kind: 'gas', colors: ['#d9b36c', '#b98a45', '#efd9a1'], campaign: 'none', levels: 0,
    tagline: 'Not on the route', world: 'Sulphuric cloud decks over a 460 °C surface.',
    story: 'The old cloud-city surveys went quiet years before the Hollowing. Flagged for a later war.', boss: '—',
  },
  {
    id: 'earth', name: 'Earth', orbit: -10.5, size: 1.0, spin: 0.5, kind: 'earth', colors: ['#2f6fb2', '#3f8f4e', '#f1f4f6'], campaign: 'main', levels: 15,
    tagline: 'Walsenburg, Colorado', world: 'Huerfano County: coal seams, rail spurs, two peaks on the horizon.',
    story: 'It started under the town. Miners came up from the No. 7 shaft emptied out — still walking, still dressed for a shift that ended months ago. The signal that hollows them is being relayed from the summit of the West Spanish Peak, and whoever keeps the relay running holds elected office in Denver. Fight from Main Street to the summit and switch it off.',
    boss: 'The Incumbent — West Spanish Peak summit (name sealed until you get there)',
    levelNames: ['Main Street', 'The No. 7 Cage', 'Cucharas Crossing', 'Walsen Arms Works', 'Lathrop Flats', 'The Coke Ovens', 'Company Store Vaults', 'La Veta Pass', 'Trinchera Tunnel', 'The Dikes', 'Bear Lake Relay', 'Cordova Pass', 'The Locker Room', 'Treeline', 'West Spanish Peak'],
  },
  {
    id: 'moon', name: 'The Moon', orbit: 0, size: 0.34, spin: 0.1, kind: 'moon', colors: ['#a9a7a3', '#75726f', '#d5d2cc'], parent: 'earth', campaign: 'optional', levels: 5, requires: 'earth',
    tagline: 'Optional · brutal', world: 'One-sixth gravity, hard vacuum, long shadows.',
    story: 'Tranquility Relay: the first bounce of the signal off-world. Five levels, no checkpoints inside them, and everything here hits harder than anything on the main route. Nobody is asking you to go.',
    boss: 'The Tranquility Warden',
  },
  {
    id: 'mars', name: 'Mars', orbit: -4, size: 0.72, spin: 0.48, kind: 'rock', colors: ['#b5532f', '#7a3219', '#e3a070'], campaign: 'main', levels: 15, requires: 'earth',
    tagline: 'The company planet', world: 'Pressurised domes along Valles Marineris; Olympus Exchange above them.',
    story: 'Elon Musk colonised Mars and the colony hardened into a company planet: an oligarchy of billionaires under glass, and underneath them millions of digital people — uploaded minds leased by the hour to run the domes they will never walk in. Break the Board\'s hold on Olympus Exchange and set every upload free.',
    boss: 'The Board, in session at Olympus Exchange',
  },
  {
    id: 'jupiter', name: 'Jupiter', orbit: 3.5, size: 2.3, spin: 1.2, kind: 'gas', colors: ['#c9a57b', '#8f5d3b', '#efe0c4'], campaign: 'main', levels: 15, requires: 'mars',
    tagline: 'The storm engine', world: 'Cloud-scraper refineries riding the upper bands.',
    story: 'The Great Red Spot is not weather any more. Refinery crews calling themselves the Becalmed tend it like a furnace, feeding lightning into the relay. Work down through the pressure decks to the eye and take the storm away from them.',
    boss: 'Mother Tempest',
  },
  {
    id: 'saturn', name: 'Saturn', orbit: 10.5, size: 1.95, spin: 1.1, kind: 'gas', colors: ['#d8c08a', '#a98a55', '#f2e6c0'], rings: true, campaign: 'main', levels: 15, requires: 'jupiter',
    tagline: 'The Ring Foundry', world: 'A shipyard strung along the Cassini Division.',
    story: 'Someone is grinding the rings into ammunition. Walsen Arms held a contract out here once, and its old proving range still has lockers nobody emptied. Shut the foundry down ring by ring.',
    boss: 'The Quartermaster',
  },
  {
    id: 'uranus', name: 'Uranus', orbit: 17, size: 1.35, spin: 0.7, kind: 'ice', colors: ['#9fd6d8', '#6fb3bd', '#d4f0ef'], campaign: 'main', levels: 15, requires: 'saturn',
    tagline: 'The sideways monastery', world: 'A seed vault sunk in the mantle of a world lying on its side.',
    story: 'The monks of the Long Night kept clocks for the whole system. They were hollowed mid-prayer, and now time in the vault runs at whatever speed the bells say. Climb a monastery where down keeps changing.',
    boss: 'The Abbot of the Long Night',
  },
  {
    id: 'neptune', name: 'Neptune', orbit: 22.3, size: 1.3, spin: 0.75, kind: 'ice', colors: ['#3457c9', '#243a8f', '#8fb0f2'], campaign: 'main', levels: 15, requires: 'uranus',
    tagline: 'The drowned fleet', world: 'Supersonic wind, diamond rain, a survey armada that never reported back.',
    story: 'Forty ships went down into the blue to find where the signal was going. They are still down there, still crewed, and they have been building something out of their own hulls.',
    boss: 'The Admiral',
  },
  {
    id: 'pluto', name: 'Pluto', orbit: 26.8, size: 0.5, spin: 0.15, kind: 'dwarf', colors: ['#c9b08f', '#8a6a52', '#efe3d2'], campaign: 'main', levels: 15, requires: 'neptune',
    tagline: 'The end of the line', world: 'Nitrogen glaciers under a sun no brighter than a streetlight.',
    story: 'Under the heart-shaped plain lies the thing every relay has been pointing at. It hollowed Walsenburg from five billion kilometres away. The Vector State Ray was built for exactly one target, and this is where you carry it.',
    boss: 'The Hollow',
  },
];
