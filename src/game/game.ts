/**
 * Composition root for Ethics of War on the Ethics I Engine.
 *
 * Adds our performance optimizations (static shadow map coverage so walking never
 * triggers 4096px refocus hitches, material freezing, pre-warmed Townie pool) and
 * exposes a live `perf()` reader combining Ethics I's FrameTiming & RenderDiagnostics.
 */
import {
  Armory,
  DEFAULT_FIRST_PERSON_BINDINGS,
  DEFAULT_WEAPON_BINDINGS,
  DamageSystem,
  DeveloperAction,
  EffectsSystem,
  EnemySystem,
  MoverSystem,
  ProjectileSystem,
  WeaponAction,
  WeaponFeedback,
  WeaponSystem,
  createFirstPersonEngine,
  type BindingMap,
  type CombatFramework,
  type CaptureMode,
  type FirstPersonEngine,
  type QualityProfile,
  type RenderStats,
} from '../../engine';
import { loadAssets } from './assets';
import { LOADOUT } from './content';
import type { LevelScript } from './levels/walsenburg';
import { ArsenalAction, ArsenalSystem } from './systems/ArsenalSystem';
import { LevelDirector, type GameEvent, type HudSnapshot } from './systems/LevelDirector';
import { TownieSystem } from './systems/TownieSystem';
import { ViewmodelSystem } from './systems/ViewmodelSystem';

export interface GameOptions {
  devMode: boolean;
  fullArsenal: boolean;
  sensitivity: number;
  fieldOfView: number;
  quality: QualityProfile;
}

export interface PerfSnapshot {
  fps: number;
  frameMs: number;
  simMs: number;
  renderMs: number;
  gpuMs: number | null;
  stutters33: number;
  stutters50: number;
  drawCalls: number;
  triangles: number;
  meshesDrawn: number;
  meshesCulled: number;
  texturesMb: number;
  resolution: string;
}

export interface Game {
  readonly engine: FirstPersonEngine;
  readonly combat: CombatFramework;
  readonly director: LevelDirector;
  readonly arsenal: ArsenalSystem;
  readonly devMode: boolean;
  play(): Promise<CaptureMode>;
  pause(): void;
  snapshot(): HudSnapshot;
  perf(): PerfSnapshot;
  subscribe(listener: (event: GameEvent) => void): () => void;
  onRunning(listener: (running: boolean) => void): () => void;
  setSensitivity(multiplier: number): void;
  command(line: string): string;
  dispose(): void;
}

const SHADOW_BY_QUALITY: Record<QualityProfile, { resolution: number; filter: 'hard' | 'low' | 'medium'; cascades: number; distance: number; moving: boolean }> = {
  low:    { resolution: 512,  filter: 'hard',   cascades: 1, distance: 120, moving: false },
  medium: { resolution: 1024, filter: 'low',    cascades: 1, distance: 120, moving: false },
  high:   { resolution: 2048, filter: 'medium', cascades: 1, distance: 120, moving: false },
  ultra:  { resolution: 2048, filter: 'medium', cascades: 2, distance: 130, moving: true },
};

export async function startGame(
  container: HTMLElement,
  script: LevelScript,
  options: GameOptions,
  report: (label: string) => void = () => {},
): Promise<Game> {
  const keys: Record<string, readonly string[]> = {
    ...DEFAULT_FIRST_PERSON_BINDINGS,
    ...DEFAULT_WEAPON_BINDINGS,
    [WeaponAction.Fire]: ['Mouse0'],
    [ArsenalAction.Slot6]: ['Digit6'],
    [ArsenalAction.Slot7]: ['Digit7'],
    [ArsenalAction.Slot8]: ['Digit8'],
    [ArsenalAction.Slot9]: ['Digit9'],
    [ArsenalAction.Slot0]: ['Digit0'],
    [ArsenalAction.Pump]: ['KeyE'],
  };
  if (!options.devMode) for (const action of Object.values(DeveloperAction)) keys[action] = [];
  const bindings: BindingMap = keys;

  let combat!: CombatFramework;
  let arsenal!: ArsenalSystem;
  let director!: LevelDirector;
  let townies!: TownieSystem;
  let viewmodel!: ViewmodelSystem;

  // Frame-time & stutter tracker attached via a lightweight engine system
  let stutters33 = 0;
  let stutters50 = 0;
  let smoothFrameMs = 16.6;
  let perfWarmup = 30;

  report('Starting the Ethics I Engine');
  const engine = await createFirstPersonEngine({
    container,
    level: script.level,
    bindings,
    movement: { maxSpeed: 8.2, jumpHeight: 1.2 },
    render: { fieldOfView: options.fieldOfView, quality: options.quality },
    physics: false,
    developer: { overlayVisible: false },
    systems: (parts) => {
      // Assemble Ethics I's public combat parts directly so custom behaviours register before WeaponSystem validates LOADOUT.
      const damage = new DamageSystem(parts.entities);
      const projectiles = new ProjectileSystem(parts.collision, damage);
      const armory = new Armory(parts.collision, parts.entities, damage, projectiles);
      for (const id of ['powerline', 'chain-arc', 'twins', 'saw-ring', 'cryo-beam', 'vector-ray']) {
        armory.register(id, () => {});
      }
      const weapons = new WeaponSystem(parts.input, parts.player, armory, { loadout: LOADOUT });
      const enemies = new EnemySystem({ entities: parts.entities, collision: parts.collision, damage, armory });
      const movers = new MoverSystem(parts.entities, parts.collision);
      const effects = new EffectsSystem(parts.renderer);
      const feedback = new WeaponFeedback({ armory, player: parts.player, entities: parts.entities, wielded: weapons.controller, audio: parts.audio, effects });
      combat = { damage, projectiles, armory, weapons, enemies, movers, effects, feedback, systems: [damage, movers, weapons, enemies, projectiles, feedback, effects] };

      townies = new TownieSystem(parts, combat);
      arsenal = new ArsenalSystem(parts, combat, options.fullArsenal);
      townies.setArsenal(arsenal);
      director = new LevelDirector(parts, combat, townies, arsenal, script);
      viewmodel = new ViewmodelSystem(parts, combat, arsenal);
      const perfSampler = {
        id: 'perf-sampler',
        render: () => {
          const ms = engine.runtime.timing.frameInterval;
          if (engine.runtime.state !== 'running') return;
          if (perfWarmup > 0) { perfWarmup--; return; }
          if (ms > 0 && ms < 1000) {
            smoothFrameMs += (ms - smoothFrameMs) * 0.12;
            if (ms > 33.3) stutters33++;
            if (ms > 50.0) stutters50++;
          }
        },
      };
      return [...combat.systems, arsenal, director, townies, viewmodel, perfSampler];
    },
  });

  // Performance tuning #1: replace Ethics I's 4096×4096 refocusing shadow map with a single
  // level-wide static shadow map (distance 120 m) so walking never triggers shadow rebuild hitches!
  engine.renderer.adjustQuality({ shadows: SHADOW_BY_QUALITY[options.quality] });

  const { hud, input, runtime, renderer } = engine;
  const baseSensitivity = input.look.sensitivity;
  input.configureLook({ sensitivity: baseSensitivity * options.sensitivity });
  hud.setVisible(false);
  const runningListeners = new Set<(running: boolean) => void>();
  runtime.onStateChanged.subscribe((state) => {
    hud.setVisible(state === 'running');
    for (const listener of runningListeners) listener(state === 'running');
  });

  try {
    const assets = await loadAssets(renderer.scene, report);
    report('Pre-warming Townie pool & freezing static materials');
    townies.attach(assets.townie);
    viewmodel.attach(assets);

    // Performance tuning #2: freeze static level materials & skip unnecessary Babylon bookkeeping
    const scene = renderer.scene;
    scene.autoClear = false;
    scene.autoClearDepthAndStencil = true;
    for (const mesh of scene.meshes) {
      if (mesh.name.startsWith('static-') && mesh.material) {
        mesh.material.freeze();
      }
    }
    renderer.shadows?.refresh();
  } catch (error) {
    engine.dispose();
    throw error;
  }

  let presented = false;
  return {
    engine,
    combat,
    director,
    arsenal,
    devMode: options.devMode,
    async play() {
      const mode = await engine.enterPlay();
      if (mode !== 'none' && !presented) {
        presented = true;
        viewmodel.present();
      }
      return mode;
    },
    pause: () => engine.leavePlay(),
    snapshot: () => director.snapshot(),
    perf(): PerfSnapshot {
      const t = runtime.timing;
      const r: RenderStats = renderer.diagnostics.read();
      return {
        fps: smoothFrameMs > 0.1 ? Math.round(1000 / smoothFrameMs) : 0,
        frameMs: smoothFrameMs,
        simMs: t.simulation,
        renderMs: t.render,
        gpuMs: r.gpuMs,
        stutters33,
        stutters50,
        drawCalls: r.drawCalls,
        triangles: r.triangles,
        meshesDrawn: r.meshes.drawn,
        meshesCulled: r.meshes.culled,
        texturesMb: r.estimatedTextureMegabytes,
        resolution: `${r.width}×${r.height}`,
      };
    },
    subscribe: (listener) => director.subscribe(listener),
    onRunning(listener) {
      runningListeners.add(listener);
      return () => runningListeners.delete(listener);
    },
    setSensitivity: (multiplier) => input.configureLook({ sensitivity: baseSensitivity * multiplier }),
    command: (line) => engine.developer?.commands.execute(line).output ?? 'developer tools are off',
    dispose: () => engine.dispose(),
  };
}
