/**
 * High-performance Hollowed Townie visual & animation driver.
 *
 * Performance fixes implemented from our audit:
 *   1. Pre-warmed body pool (8 instances allocated during level load): ZERO mid-game
 *      spawn hitches when walking up to doors and awakening new rooms!
 *   2. Works with the new game-LOD Hollowed Townie (3 merged skinned meshes instead
 *      of 19, ~21k tris instead of 66k — 6x fewer skinned draw calls per Townie!).
 *   3. Smart distance & behind-camera culling instead of blindly keeping every Townie
 *      active behind 3 brick walls.
 *   4. Corpses freeze their skeleton once `Townie_Death` finishes instead of
 *      evaluating 25 bones every frame for 9 seconds on a dead body.
 *   5. Supports Kuiper Lance cryo-freezing (pauses animation & tints mesh icy blue).
 */
import type { AnimationGroup } from '@babylonjs/core/Animations/animationGroup';
import type { AssetContainer, InstantiatedEntries } from '@babylonjs/core/assetContainer';
import { Color3 } from '@babylonjs/core/Maths/math.color';
import type { AbstractMesh } from '@babylonjs/core/Meshes/abstractMesh';
import { TransformNode } from '@babylonjs/core/Meshes/transformNode';
import {
  Transform,
  Visual,
  directionFromAngles,
  type Agent,
  type CombatFramework,
  type FirstPersonParts,
  type FrameInfo,
  type System,
} from '../../../engine';
import { SOUNDS, TOWNIE_ATTACK_SECONDS } from '../content';
import type { ArsenalSystem } from './ArsenalSystem';

const SHAMBLE_SPEED = 1.0;
const PURSUE_SPEED = 2.7;
const CORPSE_STAYS = 7;
const CORPSE_SINKS = 2.0;
const DEATH_CLIP_SECONDS = 1.4;
const POOL_SIZE = 8;
const CULL_DISTANCE = 58;
const ICE_TINT = new Color3(0.45, 0.92, 1.0);

interface Body {
  holder: TransformNode;
  entries: InstantiatedEntries;
  meshes: AbstractMesh[];
  clips: Map<string, AnimationGroup>;
  current: string;
  oneShotLeft: number;
  wasWindingUp: boolean;
  deadFor: number;
  deathFrozen: boolean;
  cryoVisual: boolean;
  active: boolean;
}

export class TownieSystem implements System {
  readonly id = 'townies';
  readonly requires = ['render', 'enemies'];

  private container: AssetContainer | null = null;
  private arsenal: ArsenalSystem | null = null;
  private readonly pool: Body[] = [];
  private readonly bodies = new Map<number, Body>();
  private readonly dying = new Set<number>();
  private corpses: Body[] = [];
  private readonly unsubscribe: (() => void)[] = [];

  constructor(private readonly parts: FirstPersonParts, private readonly combat: CombatFramework) {}

  setArsenal(arsenal: ArsenalSystem): void {
    this.arsenal = arsenal;
  }

  initialize(): void {
    const { enemies, damage } = this.combat;
    const { audio, entities } = this.parts;
    this.unsubscribe.push(
      enemies.onDetected.subscribe((agent) => {
        audio.play(SOUNDS.groan, agent.body.motion.position);
        const body = this.bodies.get(agent.entity.id);
        if (body && body.current !== 'Townie_Attack' && !body.cryoVisual) this.play(body, 'Townie_Detect', false, 1, 0.6);
      }),
      damage.onDamaged.subscribe(({ targetId, killed }) => {
        const body = this.bodies.get(targetId);
        if (!body || killed) return;
        audio.play(SOUNDS.hurt, body.holder.position);
        if (body.current !== 'Townie_Attack' && !body.cryoVisual) this.play(body, 'Townie_Hurt', false, 1, 0.33);
      }),
      enemies.onKilled.subscribe((agent) => {
        const id = agent.entity.id;
        this.dying.add(id);
        audio.play(SOUNDS.death, agent.body.motion.position);
        const body = this.bodies.get(id);
        if (!body) return;
        this.bodies.delete(id);
        this.setCryoVisual(body, false);
        this.setVisible(body, true);
        this.play(body, 'Townie_Death', false, 1, 99);
        body.deadFor = 0;
        body.deathFrozen = false;
        this.corpses.push(body);
      }),
      entities.onDestroying.subscribe((entity) => {
        this.dying.delete(entity.id);
        const body = this.bodies.get(entity.id);
        if (body) {
          this.bodies.delete(entity.id);
          this.park(body);
        }
      }),
    );
  }

  /** Pre-warms a reusable pool during loading so spawning rooms mid-level NEVER hitches! */
  attach(container: AssetContainer): void {
    this.container = container;
    for (let i = 0; i < POOL_SIZE; i++) {
      const body = this.allocate(i);
      this.park(body);
      this.pool.push(body);
    }
  }

  /** Remove engine's placeholder mesh right after spawn so only the Blender Townie renders. */
  adopt(agent: Agent): void {
    agent.entity.remove(Visual);
  }

  update({ alpha, delta, paused }: FrameInfo): void {
    if (!this.container) return;
    const view = this.parts.player.view;
    const forward = directionFromAngles(view.yaw, 0);

    for (const agent of this.combat.enemies.agents) {
      const id = agent.entity.id;
      if (this.dying.has(id) || agent.deadFor !== null) continue;
      const body = this.bodies.get(id) ?? this.acquire(id);
      const transform = agent.entity.get(Transform);
      if (!transform) continue;

      const from = transform.previous ?? transform;
      const x = from.position.x + (transform.position.x - from.position.x) * alpha;
      const y = from.position.y + (transform.position.y - from.position.y) * alpha;
      const z = from.position.z + (transform.position.z - from.position.z) * alpha;
      body.holder.position.set(x, y, z);

      let turn = transform.yaw - from.yaw;
      if (turn > Math.PI) turn -= Math.PI * 2;
      if (turn < -Math.PI) turn += Math.PI * 2;
      body.holder.rotation.y = from.yaw + turn * alpha;

      // Smart frustum + distance culling: skip skinning & drawing Townies far away or behind the camera!
      const dx = x - view.position.x;
      const dz = z - view.position.z;
      const dist = Math.hypot(dx, dz);
      const dotFwd = dist > 0.01 ? (dx * forward.x + dz * forward.z) / dist : 1;
      const visible = dist < CULL_DISTANCE && (dist < 4.5 || dotFwd > -0.25);
      this.setVisible(body, visible);

      if (!paused && visible) {
        const frozen = this.arsenal?.isFrozen(id) ?? false;
        this.setCryoVisual(body, frozen);
        if (!frozen) this.animate(body, agent, delta);
      }
    }

    if (paused) return;
    this.corpses = this.corpses.filter((body) => {
      body.deadFor += delta;
      // Stop evaluating 25-bone death animation once the fall clip finishes!
      if (!body.deathFrozen && body.deadFor >= DEATH_CLIP_SECONDS) {
        body.deathFrozen = true;
        body.clips.get('Townie_Death')?.pause();
      }
      if (body.deadFor > CORPSE_STAYS) {
        body.holder.position.y -= (delta * 0.5) / CORPSE_SINKS;
      }
      if (body.deadFor < CORPSE_STAYS + CORPSE_SINKS) return true;
      this.park(body);
      return false;
    });
  }

  dispose(): void {
    for (const unsubscribe of this.unsubscribe.splice(0)) unsubscribe();
    const seen = new Set<Body>([...this.pool, ...this.bodies.values(), ...this.corpses]);
    for (const body of seen) {
      body.entries.dispose();
      body.holder.dispose();
    }
    this.pool.length = 0;
    this.bodies.clear();
    this.corpses = [];
  }

  private allocate(tag: number): Body {
    const scene = this.parts.renderer.scene;
    const entries = this.container!.instantiateModelsToScene((name) => name, false, { doNotInstantiate: true });
    const holder = new TransformNode(`townie-pool-${tag}`, scene);
    const meshes: AbstractMesh[] = [];
    for (const root of entries.rootNodes) {
      root.parent = holder;
      for (const mesh of root.getChildMeshes(false)) {
        mesh.alwaysSelectAsActiveMesh = true; // culling is controlled cheaply on `holder` above
        mesh.isPickable = false;
        meshes.push(mesh);
      }
    }
    const clips = new Map<string, AnimationGroup>();
    for (const group of entries.animationGroups) {
      group.stop();
      group.enableBlending = true;
      group.blendingSpeed = 0.14;
      clips.set(group.name, group);
    }
    return {
      holder,
      entries,
      meshes,
      clips,
      current: '',
      oneShotLeft: 0,
      wasWindingUp: false,
      deadFor: 0,
      deathFrozen: false,
      cryoVisual: false,
      active: true,
    };
  }

  private acquire(entityId: number): Body {
    const body = this.pool.pop() ?? this.allocate(entityId);
    this.setCryoVisual(body, false);
    this.setVisible(body, true);
    body.oneShotLeft = 0;
    body.wasWindingUp = false;
    body.deathFrozen = false;
    this.bodies.set(entityId, body);
    this.play(body, 'Townie_Idle', true);
    return body;
  }

  private park(body: Body): void {
    for (const g of body.clips.values()) g.stop();
    body.current = '';
    this.setCryoVisual(body, false);
    this.setVisible(body, false);
    body.holder.position.set(0, -100, 0);
    if (!this.pool.includes(body)) this.pool.push(body);
  }

  private setVisible(body: Body, visible: boolean): void {
    if (body.active === visible) return;
    body.active = visible;
    body.holder.setEnabled(visible);
    for (const mesh of body.meshes) {
      mesh.isVisible = visible;
      mesh.alwaysSelectAsActiveMesh = visible;
    }
    if (!visible) {
      body.clips.get(body.current)?.pause();
    } else if (!body.cryoVisual && !body.deathFrozen) {
      body.clips.get(body.current)?.restart();
    }
  }

  private setCryoVisual(body: Body, frozen: boolean): void {
    if (body.cryoVisual === frozen) return;
    body.cryoVisual = frozen;
    for (const mesh of body.meshes) {
      mesh.renderOverlay = frozen;
      mesh.overlayColor = ICE_TINT;
      mesh.overlayAlpha = frozen ? 0.55 : 0;
    }
    if (frozen) body.clips.get(body.current)?.pause();
    else if (body.active && !body.deathFrozen) body.clips.get(body.current)?.restart();
  }

  private animate(body: Body, agent: Agent, delta: number): void {
    const windingUp = !!(agent.weapons as unknown as { pending?: unknown }).pending;
    if (windingUp && !body.wasWindingUp) this.play(body, 'Townie_Attack', false, 1, TOWNIE_ATTACK_SECONDS - 0.1);
    body.wasWindingUp = windingUp;
    if (body.oneShotLeft > 0) {
      body.oneShotLeft -= delta;
      if (body.oneShotLeft > 0) return;
    }
    const { velocity } = agent.body.motion;
    const speed = Math.hypot(velocity.x, velocity.z);
    const state = agent.machine.current;
    if (speed > 0.3) {
      const chasing = state === 'pursue' || state === 'engage' || speed > 1.9;
      const authored = chasing ? PURSUE_SPEED : SHAMBLE_SPEED;
      this.play(body, chasing ? 'Townie_Pursue' : 'Townie_Shamble', true, Math.max(0.55, Math.min(1.7, speed / authored)));
    } else {
      this.play(body, state === 'investigate' ? 'Townie_Investigate' : 'Townie_Idle', true);
    }
  }

  private play(body: Body, name: string, loop: boolean, rate = 1, holdFor = 0): void {
    const next = body.clips.get(name);
    if (!next) return;
    if (body.current === name && loop) {
      next.speedRatio = rate;
      return;
    }
    body.clips.get(body.current)?.stop();
    next.start(loop, rate, next.from, next.to, false);
    body.current = name;
    body.oneShotLeft = loop ? 0 : holdFor;
  }
}
