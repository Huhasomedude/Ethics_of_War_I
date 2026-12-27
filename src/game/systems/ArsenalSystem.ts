/**
 * Game-layer mechanics for all 10 Ethics of War weapons (keys 1–0).
 *
 * Uses Ethics I Engine's public `armory.register()` and `damage.setModifier()` hooks
 * so the engine itself stays 100% unmodified while every weapon gets bespoke behaviour:
 *   - 10-slot selection (keys 1–9, 0)
 *   - Daisy Powerline 880-HV: 5.0 s lead pellet breech load + manual 3–10 pump pressure (30%..100%)
 *   - La Veta Lamp: chaining carbide lightning arcs + thermal overheat
 *   - Spanish Peaks Twins: spin-up rotary autocannon whose twin streams widen with heat
 *   - Raton Thumper: bouncing seismic charges + RMB remote detonation
 *   - Ring Auger: ricocheting boomerang saw-rings that refund ammo when caught
 *   - Kuiper Lance: cryo beam that freezes Townies solid for 2.5× shatter damage
 *   - Vector State Ray: spacetime singularity beam that pulls enemies inward & slows time
 */
import { StandardMaterial } from '@babylonjs/core/Materials/standardMaterial';
import { Color3 } from '@babylonjs/core/Maths/math.color';
import { Vector3 } from '@babylonjs/core/Maths/math.vector';
import { CreateCylinder } from '@babylonjs/core/Meshes/Builders/cylinderBuilder';
import { CreateSphere } from '@babylonjs/core/Meshes/Builders/sphereBuilder';
import { CreateTorus } from '@babylonjs/core/Meshes/Builders/torusBuilder';
import type { Mesh } from '@babylonjs/core/Meshes/mesh';
import {
  Health,
  Transform,
  addScaled,
  clamp,
  clone,
  cross,
  directionFromAngles,
  dot,
  entityCenter,
  lengthOf,
  normalize,
  rightFromYaw,
  scale,
  sub,
  vec3,
  WeaponAction,
  type Attack,
  type CombatFramework,
  type FirstPersonParts,
  type FrameInfo,
  type ReadonlyVec3,
  type System,
  type Vec3,
} from '../../../engine';
import type { WeaponId } from '../assets';
import { LOADOUT, SOUNDS, pumpSound } from '../content';

export const ArsenalAction = {
  Slot6: 'arsenal.slot6',
  Slot7: 'arsenal.slot7',
  Slot8: 'arsenal.slot8',
  Slot9: 'arsenal.slot9',
  Slot0: 'arsenal.slot0',
  Pump: 'arsenal.pump',
} as const;

export const EXTRA_SLOT_ACTIONS = [
  ArsenalAction.Slot6,
  ArsenalAction.Slot7,
  ArsenalAction.Slot8,
  ArsenalAction.Slot9,
  ArsenalAction.Slot0,
] as const;

export const POWERLINE_LOAD_SECONDS = 5.0;
const POWERLINE_BASE_FULL_DAMAGE = 350; // 10 pumps = 350 dmg (770 headshot) -> 1-shots small, medium & large!

export interface PowerlineSnapshot {
  pelletLoaded: boolean;
  loading: boolean;
  loadProgress: number; // 0..1
  loadRemaining: number;
  pumps: number; // 0..10
  damagePercent: number; // 0 when <3, else 30..100
  pelletsReserve: number;
  pumpSwing: number; // 0..1 lever animation
  hint: string;
}

export interface ArsenalSnapshot {
  slotIndex: number; // 0..9
  weaponId: WeaponId;
  unlocked: ReadonlySet<WeaponId>;
  powerline: PowerlineSnapshot;
  lampHeat: number;
  lampOverheated: boolean;
  twinsSpin: number;
  twinsHeat: number;
  thumperActive: number;
  ringsInFlight: number;
  vectorActive: boolean;
  cryoActive: boolean;
  notice: string | null;
}

interface FlyingRing {
  mesh: Mesh;
  position: Vec3;
  velocity: Vec3;
  age: number;
  bounces: number;
  returning: boolean;
  hitCooldown: Map<number, number>;
}

interface VectorBeam {
  origin: Vec3;
  focus: Vec3;
  direction: Vec3;
  age: number;
  duration: number;
  beamMesh: Mesh;
  coreMesh: Mesh;
  rings: Mesh[];
  damageTick: number;
}

export class ArsenalSystem implements System {
  readonly id = 'arsenal';
  readonly requires = ['input', 'player', 'weapons', 'enemies', 'render'];

  readonly unlocked = new Set<WeaponId>();
  campaignProgression = false;

  // Powerline 880 state
  private pelletLoaded = false;
  private loadLeft = 0;
  private loadPelletCueDone = false;
  private pumps = 0;
  private pelletsReserve = 24;
  private pumpCooldown = 0;
  private pumpSwing = 0;

  // Weapon-specific telemetry states
  private lampHeat = 0;
  private lampOverheated = false;
  private twinsSpin = 0;
  private twinsHeat = 0;
  private twinsSide = 1;
  private cryoBeamLeft = 0;
  private noticeText: string | null = null;
  private noticeLeft = 0;
  private cameraFovBase = 78;

  // Active custom entities
  private rings: FlyingRing[] = [];
  private vectorBeam: VectorBeam | null = null;
  private readonly chill = new Map<number, number>(); // entityId -> 0..1
  private readonly frozenUntil = new Map<number, number>(); // entityId -> remaining seconds

  // Shared emissive materials for dynamic VFX
  private ringMat: StandardMaterial | null = null;
  private voidMat: StandardMaterial | null = null;
  private goldMat: StandardMaterial | null = null;

  // Callbacks to notify ViewmodelSystem of weapon-specific motion events
  readonly events = {
    onPowerlineFire: new Set<(pumps: number) => void>(),
    onThumperFire: new Set<() => void>(),
    onNailFire: new Set<() => void>(),
    onRingFire: new Set<() => void>(),
    onVectorFire: new Set<() => void>(),
    onMessage: new Set<(text: string, tone: 'info' | 'secret' | 'warn') => void>(),
  };

  private readonly unsubscribe: (() => void)[] = [];

  constructor(
    private readonly parts: FirstPersonParts,
    private readonly combat: CombatFramework,
    startWithAll = true,
  ) {
    this.campaignProgression = !startWithAll;
    if (startWithAll) {
      for (const w of LOADOUT) this.unlocked.add(w.id as WeaponId);
    } else {
      this.unlocked.add('huerfano-45');
    }
  }

  initialize(): void {
    const { armory, damage, weapons } = this.combat;
    this.cameraFovBase = this.parts.renderer.settings.fieldOfView;

    armory.register('powerline', (_spec, attack) => this.handlePowerlineTrigger(attack));
    armory.register('chain-arc', (_spec, attack) => this.handleChainArc(attack));
    armory.register('twins', (_spec, attack) => this.handleTwins(attack));
    armory.register('saw-ring', (_spec, attack) => this.handleSawRing(attack));
    armory.register('cryo-beam', (_spec, attack) => this.handleCryoBeam(attack));
    armory.register('vector-ray', (_spec, attack) => this.handleVectorRay(attack));

    // Shatter bonus: frozen enemies take 2.5× damage from any non-cryo weapon!
    damage.setModifier('cryo-shatter', (amount, info, target) => {
      if (info.type === 'cryo') return amount;
      const left = this.frozenUntil.get(target.id);
      if (!left || left <= 0) return amount;
      this.frozenUntil.delete(target.id);
      this.chill.delete(target.id);
      const center = entityCenter(target);
      if (center) {
        this.combat.effects.blast(center, 1.8, '#88f4ff', 0.3);
        this.parts.audio.play(SOUNDS.cryoShatter, center);
      }
      this.flashNotice('CRYO SHATTER  ×2.5');
      return amount * 2.5;
    });

    this.unsubscribe.push(
      weapons.controller.onFired.subscribe(() => {
        const id = weapons.controller.current.id as WeaponId;
        if (id === 'cucharas-stoper') this.parts.audio.play(SOUNDS.stoperBoom);
        else if (id === 'trinchera-nailer') for (const fn of this.events.onNailFire) fn();
        else if (id === 'raton-thumper') for (const fn of this.events.onThumperFire) fn();
      }),
      weapons.controller.onSwitched.subscribe((w) => {
        if (w.id !== 'powerline-880' && this.loadLeft > 0) {
          this.loadLeft = 0; // cancel mid-load if holstered
        }
      }),
      this.parts.entities.onDestroying.subscribe((entity) => {
        this.chill.delete(entity.id);
        this.frozenUntil.delete(entity.id);
      }),
    );
  }

  unlockWeapon(id: WeaponId, selectNow = false): boolean {
    const added = !this.unlocked.has(id);
    this.unlocked.add(id);
    if (selectNow) this.combat.weapons.controller.select(id);
    return added;
  }

  unlockAll(): void {
    for (const w of LOADOUT) this.unlocked.add(w.id as WeaponId);
    this.pelletsReserve = Math.max(this.pelletsReserve, 24);
    this.combat.weapons.controller.refill();
  }

  isFrozen(entityId: number): boolean {
    return (this.frozenUntil.get(entityId) ?? 0) > 0;
  }

  chillLevel(entityId: number): number {
    return this.isFrozen(entityId) ? 1 : (this.chill.get(entityId) ?? 0);
  }

  snapshot(): ArsenalSnapshot {
    const { controller } = this.combat.weapons;
    const weaponId = controller.current.id as WeaponId;
    const slotIndex = Math.max(0, LOADOUT.findIndex((w) => w.id === weaponId));
    const loading = this.loadLeft > 0;
    const damagePercent = this.pumps >= 3 ? Math.min(100, this.pumps * 10) : 0;
    let hint = '';
    if (loading) hint = `LOADING LEAD PELLET (${this.loadLeft.toFixed(1)}s)`;
    else if (!this.pelletLoaded) hint = this.pelletsReserve > 0 ? '[R] OR [LMB] LOAD LEAD PELLET (5.0s)' : 'OUT OF LEAD PELLETS';
    else if (this.pumps < 3) hint = `[RMB / E] PUMP  (${this.pumps}/3 MIN · ${this.pumps}/10 MAX)`;
    else if (this.pumps < 10) hint = `READY ${damagePercent}% DMG · [RMB / E] PUMP MORE OR [LMB] FIRE`;
    else hint = 'MAX PRESSURE 100% — ONE-SHOT READY [LMB]';

    return {
      slotIndex,
      weaponId,
      unlocked: this.unlocked,
      powerline: {
        pelletLoaded: this.pelletLoaded,
        loading,
        loadProgress: loading ? clamp(1 - this.loadLeft / POWERLINE_LOAD_SECONDS, 0, 1) : this.pelletLoaded ? 1 : 0,
        loadRemaining: this.loadLeft,
        pumps: this.pumps,
        damagePercent,
        pelletsReserve: this.pelletsReserve,
        pumpSwing: this.pumpSwing,
        hint,
      },
      lampHeat: this.lampHeat,
      lampOverheated: this.lampOverheated,
      twinsSpin: this.twinsSpin,
      twinsHeat: this.twinsHeat,
      thumperActive: this.activeThumperCharges().length,
      ringsInFlight: this.rings.length,
      vectorActive: !!this.vectorBeam,
      cryoActive: this.cryoBeamLeft > 0,
      notice: this.noticeLeft > 0 ? this.noticeText : null,
    };
  }

  fixedUpdate(dt: number): void {
    const { input, audio } = this.parts;
    const { controller } = this.combat.weapons;

    // 1) Handle extra slot keys 6..0 AND enforce unlocked weapons in Campaign Progression mode
    EXTRA_SLOT_ACTIONS.forEach((action, idx) => {
      if (input.wasPressed(action)) {
        const target = LOADOUT[5 + idx];
        if (target && this.unlocked.has(target.id as WeaponId)) controller.select(target.id);
        else if (target) this.flashNotice(`${target.name.toUpperCase()} NOT FOUND YET`);
      }
    });
    if (this.campaignProgression && !this.unlocked.has(controller.current.id as WeaponId)) {
      controller.select('huerfano-45');
    }

    const currentId = controller.current.id as WeaponId;

    // 2) Daisy Powerline 880-HV manual 5.0 s pellet loading + manual pumping
    this.tickPowerline(dt, currentId === 'powerline-880');

    // 3) La Veta Lamp cooling
    if (this.lampHeat > 0) {
      this.lampHeat = Math.max(0, this.lampHeat - dt * (this.lampOverheated ? 0.52 : 0.38));
      if (this.lampOverheated && this.lampHeat <= 0.05) this.lampOverheated = false;
    }

    // 4) Spanish Peaks Twins spin-up / spin-down
    const firingTwins = currentId === 'spanish-peaks-twins' && input.isDown(WeaponAction.Fire) && (controller.ammo?.magazine ?? 0) > 0;
    this.twinsSpin = clamp(this.twinsSpin + dt * (firingTwins ? 2.4 : -1.5), 0, 1);
    if (!firingTwins) this.twinsHeat = Math.max(0, this.twinsHeat - dt * 0.42);

    // 5) Raton Thumper: RMB remote detonates all active seismic charges!
    if (currentId === 'raton-thumper' && input.wasPressed(WeaponAction.Alternate)) {
      const charges = this.activeThumperCharges();
      if (charges.length > 0) {
        for (const p of charges) {
          this.combat.damage.applyRadial(
            this.parts.collision,
            p.position,
            5.6,
            { amount: 125, type: 'explosive', sourceId: this.parts.player.entity.id },
            this.parts.player.entity.id,
          );
          this.combat.effects.blast(p.position, 5.4, '#ff7d24', 0.42);
          audio.play(SOUNDS.thumperDetonate, p.position);
          p.age = p.spec.lifetime + 1; // let ProjectileSystem clean it up on next tick
        }
        this.flashNotice(`DETONATED ${charges.length} SEISMIC CHARGE${charges.length > 1 ? 'S' : ''}`);
      }
    }

    // 6) Cryo freeze timers & velocity lock on frozen Townies
    this.cryoBeamLeft = Math.max(0, this.cryoBeamLeft - dt);
    for (const [id, left] of [...this.frozenUntil]) {
      const next = left - dt;
      if (next <= 0) {
        this.frozenUntil.delete(id);
        this.chill.set(id, 0);
      } else {
        this.frozenUntil.set(id, next);
      }
    }
    for (const [id, c] of [...this.chill]) {
      if (!this.frozenUntil.has(id)) {
        const next = c - dt * 0.18;
        if (next <= 0) this.chill.delete(id);
        else this.chill.set(id, next);
      }
    }
    for (const agent of this.combat.enemies.agents) {
      if (agent.deadFor !== null) continue;
      if (this.isFrozen(agent.entity.id)) {
        agent.body.motion.velocity.x = 0;
        agent.body.motion.velocity.z = 0;
        agent.attacking = false;
      } else {
        const c = this.chill.get(agent.entity.id) ?? 0;
        if (c > 0.1) {
          const factor = 1 - c * 0.55;
          agent.body.motion.velocity.x *= factor;
          agent.body.motion.velocity.z *= factor;
        }
      }
    }

    // 7) Ring Auger flying boomerang saw-rings
    this.tickRings(dt);

    // 8) Vector State Ray spacetime singularity vortex & gravitational pull
    this.tickVectorBeam(dt);

    if (this.noticeLeft > 0) this.noticeLeft = Math.max(0, this.noticeLeft - dt);
  }

  update({ delta, paused }: FrameInfo): void {
    if (paused) return;
    if (this.pumpSwing > 0) this.pumpSwing = Math.max(0, this.pumpSwing - delta * 3.0);
    // Subtle spacetime FOV warp while Vector State Ray is firing
    const wantFov = this.vectorBeam
      ? this.cameraFovBase + Math.sin(this.vectorBeam.age * 16) * 2.5 + 8.5
      : this.cameraFovBase;
    const cur = this.parts.renderer.settings.fieldOfView;
    if (Math.abs(cur - wantFov) > 0.1) {
      this.parts.renderer.configure({ fieldOfView: cur + (wantFov - cur) * Math.min(1, delta * 9) });
    }
  }

  dispose(): void {
    for (const unsubscribe of this.unsubscribe.splice(0)) unsubscribe();
    this.combat.damage.removeModifier('cryo-shatter');
    for (const ring of this.rings) ring.mesh.dispose();
    this.rings = [];
    this.clearVectorBeam();
    this.ringMat?.dispose();
    this.voidMat?.dispose();
    this.goldMat?.dispose();
  }

  // ------------------------------------------------------------------ Daisy Powerline 880-HV
  private tickPowerline(dt: number, equipped: boolean): void {
    const { input, audio } = this.parts;
    this.pumpCooldown = Math.max(0, this.pumpCooldown - dt);

    if (this.loadLeft > 0) {
      this.loadLeft -= dt;
      if (!this.loadPelletCueDone && this.loadLeft <= POWERLINE_LOAD_SECONDS * 0.45) {
        this.loadPelletCueDone = true;
        audio.play(SOUNDS.powerlinePelletIn);
      }
      if (this.loadLeft <= 0) {
        this.loadLeft = 0;
        this.pelletLoaded = true;
        this.pelletsReserve = Math.max(0, this.pelletsReserve - 1);
        audio.play(SOUNDS.powerlineBoltClose);
        this.flashNotice('LEAD PELLET SEATED — PUMP 3–10× [RMB / E]');
      }
      return;
    }

    if (!equipped) return;

    // Press R to load a new lead pellet (5.0 seconds)
    if (input.wasPressed(WeaponAction.Reload)) {
      this.beginPowerlineLoad();
      return;
    }

    // Press RMB or E to manually pump (1..10 pumps)
    if (input.wasPressed(WeaponAction.Alternate) || input.wasPressed(ArsenalAction.Pump)) {
      if (!this.pelletLoaded) {
        audio.play(SOUNDS.powerlineDry);
        this.flashNotice('LOAD A LEAD PELLET FIRST [R] (5.0s)');
        return;
      }
      if (this.pumpCooldown > 0) return;
      if (this.pumps >= 10) {
        audio.play(SOUNDS.powerlineDry);
        this.flashNotice('MAX PRESSURE (10/10 PUMPS — 100% DAMAGE)');
        return;
      }
      this.pumps++;
      this.pumpCooldown = 0.28;
      this.pumpSwing = 1.0;
      audio.play(pumpSound(this.pumps));
      if (this.pumps === 3) this.flashNotice('MIN PRESSURE REACHED — 30% DAMAGE READY');
      else if (this.pumps === 10) this.flashNotice('10/10 PUMPS — FULL STRENGTH ONE-SHOT READY!');
    }
  }

  private beginPowerlineLoad(): void {
    if (this.loadLeft > 0) return;
    if (this.pelletLoaded) {
      this.flashNotice('PELLET ALREADY IN BREECH — PUMP WITH [RMB / E]');
      return;
    }
    if (this.pelletsReserve <= 0) {
      this.parts.audio.play(SOUNDS.powerlineDry);
      this.flashNotice('OUT OF LEAD PELLETS');
      return;
    }
    this.loadLeft = POWERLINE_LOAD_SECONDS;
    this.loadPelletCueDone = false;
    this.parts.audio.play(SOUNDS.powerlineBoltOpen);
    this.flashNotice('SEATING LEAD PELLET — 5.0 SECONDS');
  }

  private handlePowerlineTrigger(attack: Attack): void {
    const { audio, player } = this.parts;
    if (this.loadLeft > 0) return;
    if (!this.pelletLoaded) {
      this.beginPowerlineLoad();
      return;
    }
    if (this.pumps < 3) {
      audio.play(SOUNDS.powerlineDry);
      this.flashNotice(`NEED 3+ PUMPS TO FIRE (${this.pumps}/3) — PRESS [RMB / E]`);
      return;
    }

    const pumpsUsed = this.pumps;
    const damageFraction = clamp(pumpsUsed * 0.1, 0.3, 1.0); // 3->30%, 4->40%, ..., 10->100%
    const totalDamage = POWERLINE_BASE_FULL_DAMAGE * damageFraction;
    const pierces = pumpsUsed >= 8;

    this.pumps = 0;
    this.pelletLoaded = false;

    audio.play(SOUNDS.powerlineCrack);
    if (pumpsUsed >= 7) audio.play(SOUNDS.powerlineBoom);
    player.kick(-0.025 * pumpsUsed * 0.35, (Math.random() - 0.5) * 0.015, 7);
    for (const fn of this.events.onPowerlineFire) fn(pumpsUsed);

    // Pinpoint high-velocity pellet ray (pierces enemies when >= 8 pumps!)
    const { armory } = this.combat;
    const dir = normalize(attack.direction);
    const ignore = new Set(attack.ignore);
    let lastEnd: ReadonlyVec3 = addScaled(attack.origin, dir, 180);
    const maxHits = pierces ? 4 : 1;

    for (let h = 0; h < maxHits; h++) {
      const trace = armory.collision.raycast(attack.origin, dir, 180, { ignore });
      lastEnd = trace.position;
      if (!trace.collider) break;
      const entityId = trace.collider.entityId;
      armory.onImpact.emit({ point: trace.position, normal: trace.normal, entityId, mode: attack.mode, direction: dir });
      if (entityId === undefined) break; // stopped by wall
      armory.damage.apply(entityId, {
        amount: totalDamage,
        type: 'air-pellet',
        sourceId: attack.ownerId,
        point: trace.position,
        direction: dir,
      });
      this.combat.effects.flash(trace.position, pumpsUsed >= 8 ? '#ffffff' : '#ffe099', 0.25 + pumpsUsed * 0.04, 0.24);
      ignore.add(trace.collider.id);
    }
    this.combat.effects.tracer(addScaled(attack.origin, dir, 0.5), lastEnd, pumpsUsed >= 9 ? '#ffffff' : '#ffe8b8', 0.14);
    if (pumpsUsed >= 8) {
      this.combat.effects.blast(lastEnd, 1.4, '#e6f6ff', 0.22);
    }
  }

  // ------------------------------------------------------------------ 5. La Veta Lamp (Chaining Carbide Arc)
  private handleChainArc(attack: Attack): void {
    const { audio, collision, entities } = this.parts;
    const { armory, effects } = this.combat;
    if (this.lampOverheated) {
      audio.play(SOUNDS.powerlineDry);
      return;
    }
    this.lampHeat = Math.min(1, this.lampHeat + 0.055);
    if (this.lampHeat >= 0.99) {
      this.lampOverheated = true;
      audio.play(SOUNDS.arcVent);
      this.flashNotice('LA VETA LAMP OVERHEATED — VENTING');
    }
    audio.play(SOUNDS.arcZap);

    const dir = attack.scatter();
    const trace = collision.raycast(attack.origin, dir, 16, { ignore: attack.ignore });
    const start = addScaled(attack.origin, dir, 0.45);
    this.drawArcBolt(start, trace.position, '#5ce4ff');

    const hitId = trace.collider?.entityId;
    if (hitId === undefined) {
      if (trace.collider) effects.flash(trace.position, '#78eeff', 0.2, 0.14);
      return;
    }
    armory.damage.apply(hitId, { amount: 15, type: 'electric', sourceId: attack.ownerId, point: trace.position, direction: dir });
    effects.flash(trace.position, '#90f4ff', 0.26, 0.18);

    // Chain lightning to up to 3 nearby enemies within 6.5m!
    const struck = new Set<number>([hitId]);
    let anchor: ReadonlyVec3 = trace.position;
    for (let jump = 0; jump < 3; jump++) {
      let bestId: number | null = null;
      let bestPos: ReadonlyVec3 | null = null;
      let bestDist = 6.5;
      for (const e of entities.withComponents(Health, Transform)) {
        if (e.id === attack.ownerId || struck.has(e.id) || (e.get(Health)?.current ?? 0) <= 0) continue;
        const c = entityCenter(e);
        if (!c) continue;
        const d = lengthOf(sub(c, anchor));
        if (d < bestDist) {
          bestDist = d;
          bestId = e.id;
          bestPos = c;
        }
      }
      if (bestId === null || !bestPos) break;
      struck.add(bestId);
      this.drawArcBolt(anchor, bestPos, '#98f5ff');
      armory.damage.apply(bestId, { amount: 11, type: 'electric', sourceId: attack.ownerId, point: bestPos });
      effects.flash(bestPos, '#98f5ff', 0.22, 0.16);
      anchor = bestPos;
    }
  }

  private drawArcBolt(from: ReadonlyVec3, to: ReadonlyVec3, color: string): void {
    const mid = vec3(
      (from.x + to.x) * 0.5 + (Math.random() - 0.5) * 0.35,
      (from.y + to.y) * 0.5 + (Math.random() - 0.5) * 0.35,
      (from.z + to.z) * 0.5 + (Math.random() - 0.5) * 0.35,
    );
    this.combat.effects.tracer(from, mid, color, 0.09);
    this.combat.effects.tracer(mid, to, color, 0.09);
  }

  // ------------------------------------------------------------------ 6. Spanish Peaks Twins (Twin Rotary Drill)
  private handleTwins(attack: Attack): void {
    const { audio, collision } = this.parts;
    const { armory } = this.combat;
    if (this.twinsSpin < 0.25) return; // quick spin-up feel
    this.twinsHeat = Math.min(1, this.twinsHeat + 0.022);
    audio.play(SOUNDS.twinsShot);

    const yaw = Math.atan2(attack.direction.x, attack.direction.z);
    const right = rightFromYaw(yaw);
    const up = cross(right, attack.direction);
    // Barrels drift slightly further apart horizontally as heat builds!
    const drift = 0.012 + this.twinsHeat * 0.065;
    this.twinsSide = -this.twinsSide;

    for (const s of [-1, 1]) {
      const dir = normalize(
        addScaled(
          addScaled(attack.direction, right, s * drift + (Math.random() - 0.5) * 0.02),
          up,
          (Math.random() - 0.5) * (0.018 + this.twinsHeat * 0.03),
        ),
      );
      const origin = addScaled(attack.origin, right, s * 0.14);
      const trace = collision.raycast(origin, dir, 110, { ignore: attack.ignore });
      this.combat.effects.tracer(addScaled(origin, dir, 0.6), trace.position, this.twinsHeat > 0.65 ? '#ff5522' : '#ffaa44', 0.055);
      if (!trace.collider) continue;
      const entityId = trace.collider.entityId;
      armory.onImpact.emit({ point: trace.position, normal: trace.normal, entityId, mode: attack.mode, direction: dir });
      if (entityId !== undefined) {
        armory.damage.apply(entityId, { amount: 11, type: 'bullet', sourceId: attack.ownerId, point: trace.position, direction: dir });
      }
    }
  }

  // ------------------------------------------------------------------ 8. Ring Auger (Ricochet Boomerang Saw-Ring)
  private handleSawRing(attack: Attack): void {
    const scene = this.parts.renderer.scene;
    if (!this.ringMat) {
      this.ringMat = new StandardMaterial('saw-ring-mat', scene);
      this.ringMat.diffuseColor = new Color3(0.95, 0.68, 0.25);
      this.ringMat.emissiveColor = new Color3(1.0, 0.55, 0.12);
      this.ringMat.specularColor = Color3.White();
    }
    const mesh = CreateTorus(`saw-ring-${performance.now()}`, { diameter: 0.34, thickness: 0.045, tessellation: 18 }, scene);
    mesh.material = this.ringMat;
    mesh.isPickable = false;

    const dir = normalize(attack.direction);
    const start = addScaled(attack.origin, dir, 0.7);
    mesh.position.set(start.x, start.y, start.z);
    this.rings.push({
      mesh,
      position: clone(start),
      velocity: scale(dir, 28),
      age: 0,
      bounces: 4,
      returning: false,
      hitCooldown: new Map(),
    });
    this.parts.audio.play(SOUNDS.ringLaunch);
    for (const fn of this.events.onRingFire) fn();
  }

  private tickRings(dt: number): void {
    if (this.rings.length === 0) return;
    const { collision, entities, player, audio } = this.parts;
    const playerPos = addScaled(player.position, vec3(0, 1.15, 0), 1);

    this.rings = this.rings.filter((ring) => {
      ring.age += dt;
      for (const [k, v] of [...ring.hitCooldown]) {
        if (v - dt <= 0) ring.hitCooldown.delete(k);
        else ring.hitCooldown.set(k, v - dt);
      }

      if (ring.age > 0.75 || ring.bounces <= 1) ring.returning = true;
      if (ring.returning) {
        const toPlayer = sub(playerPos, ring.position);
        const dist = lengthOf(toPlayer);
        if (dist < 1.35) {
          // Caught the returning ring -> refund +1 ammo!
          const ammo = this.combat.weapons.controller.ammo as { magazine: number; reserve: number } | null;
          if (this.combat.weapons.controller.current.id === 'ring-auger' && ammo) {
            ammo.magazine = Math.min(5, ammo.magazine + 1);
          }
          audio.play(SOUNDS.ringCatch);
          this.flashNotice('SAW-RING CAUGHT  +1 AMMO');
          ring.mesh.dispose();
          return false;
        }
        const desired = scale(normalize(toPlayer), 26);
        ring.velocity.x += (desired.x - ring.velocity.x) * Math.min(1, dt * 6.5);
        ring.velocity.y += (desired.y - ring.velocity.y) * Math.min(1, dt * 6.5);
        ring.velocity.z += (desired.z - ring.velocity.z) * Math.min(1, dt * 6.5);
      }

      const end = addScaled(ring.position, ring.velocity, dt);
      const trace = collision.traceBox(ring.position, end, vec3(0.14, 0.08, 0.14), { ignore: new Set([player.colliderId]) });
      if (trace.collider) {
        const eid = trace.collider.entityId;
        if (eid !== undefined && entities.get(eid)?.tags.has('enemy')) {
          if (!ring.hitCooldown.has(eid)) {
            ring.hitCooldown.set(eid, 0.3);
            this.combat.damage.apply(eid, { amount: 52, type: 'saw', sourceId: player.entity.id, point: trace.position });
            this.combat.effects.flash(trace.position, '#ffaa33', 0.32, 0.18);
            audio.play(SOUNDS.ringBounce, trace.position);
          }
          ring.position = end; // slices straight through!
        } else if (trace.normal && ring.bounces > 0) {
          ring.bounces--;
          const into = dot(ring.velocity, trace.normal);
          ring.velocity = addScaled(ring.velocity, trace.normal, -2 * into);
          ring.position = addScaled(trace.position, trace.normal, 0.06);
          this.combat.effects.flash(trace.position, '#ffcc66', 0.25, 0.16);
          audio.play(SOUNDS.ringBounce, trace.position);
        } else {
          ring.returning = true;
          ring.position = trace.position;
        }
      } else {
        ring.position = end;
      }

      ring.mesh.position.set(ring.position.x, ring.position.y, ring.position.z);
      ring.mesh.rotation.y += dt * 28;
      ring.mesh.rotation.x = 0.18;

      if (ring.age > 5.0) {
        ring.mesh.dispose();
        return false;
      }
      return true;
    });
  }

  // ------------------------------------------------------------------ 9. Kuiper Lance (Cryo Beam)
  private handleCryoBeam(attack: Attack): void {
    const { collision, audio } = this.parts;
    const { armory, effects } = this.combat;
    this.cryoBeamLeft = 0.18;
    audio.play(SOUNDS.cryoBeam);

    const dir = attack.scatter();
    const trace = collision.raycast(attack.origin, dir, 30, { ignore: attack.ignore });
    effects.tracer(addScaled(attack.origin, dir, 0.55), trace.position, '#5ef4ff', 0.12);
    effects.flash(trace.position, '#9dfaff', 0.2, 0.14);

    const entityId = trace.collider?.entityId;
    if (entityId === undefined) return;
    armory.damage.apply(entityId, { amount: 7, type: 'cryo', sourceId: attack.ownerId, point: trace.position, direction: dir });

    if (!this.isFrozen(entityId)) {
      const next = (this.chill.get(entityId) ?? 0) + 0.16;
      if (next >= 1.0) {
        this.chill.set(entityId, 1.0);
        this.frozenUntil.set(entityId, 4.5);
        audio.play(SOUNDS.cryoFreeze, trace.position);
        effects.blast(trace.position, 1.2, '#66f0ff', 0.25);
        this.flashNotice('TARGET FROZEN — HIT WITH ANY WEAPON TO SHATTER ×2.5');
      } else {
        this.chill.set(entityId, next);
      }
    }
  }

  // ------------------------------------------------------------------ 0. Vector State Ray (Spacetime Singularity!)
  private handleVectorRay(attack: Attack): void {
    const { collision, audio, player } = this.parts;
    const scene = this.parts.renderer.scene;
    this.clearVectorBeam();

    const dir = normalize(attack.direction);
    const trace = collision.raycast(attack.origin, dir, 65, { ignore: attack.ignore });
    const yaw = Math.atan2(dir.x, dir.z);
    const right = rightFromYaw(yaw);
    const up = cross(dir, right);
    // Anchor beam start at the Vector State Ray's emitter prongs so it lances diagonally into the crosshair
    const start = addScaled(addScaled(addScaled(attack.origin, right, 0.24), up, -0.16), dir, 0.95);
    // Focus singularity slightly in front of wall so it visibly pulls enemies into mid-air
    const focus = trace.normal ? addScaled(trace.position, trace.normal, 1.4) : trace.position;

    if (!this.voidMat) {
      this.voidMat = new StandardMaterial('vsr-void', scene);
      this.voidMat.diffuseColor = Color3.Black();
      this.voidMat.emissiveColor = new Color3(0.68, 0.22, 1.0);
      this.voidMat.disableLighting = true;
      this.voidMat.alpha = 0.52;
    }
    if (!this.goldMat) {
      this.goldMat = new StandardMaterial('vsr-gold', scene);
      this.goldMat.diffuseColor = Color3.Black();
      this.goldMat.emissiveColor = new Color3(1.0, 0.84, 0.36);
      this.goldMat.disableLighting = true;
      this.goldMat.alpha = 0.92;
    }

    const span = Math.max(1, lengthOf(sub(focus, start)));
    const beamMesh = CreateCylinder('vsr-beam', { height: span, diameterTop: 0.36, diameterBottom: 0.11, tessellation: 14 }, scene);
    beamMesh.material = this.voidMat;
    beamMesh.isPickable = false;
    const mid = scale(addScaled(start, focus, 1), 0.5);
    beamMesh.position.set(mid.x, mid.y, mid.z);
    const targetV = new Vector3(focus.x, focus.y, focus.z);
    beamMesh.lookAt(targetV);
    beamMesh.rotate(Vector3.Right(), Math.PI / 2);

    const coreMesh = CreateSphere('vsr-core', { diameter: 1.5, segments: 16 }, scene);
    coreMesh.material = this.voidMat;
    coreMesh.position.set(focus.x, focus.y, focus.z);
    coreMesh.isPickable = false;

    const rings: Mesh[] = [];
    for (let i = 0; i < 3; i++) {
      const r = CreateTorus(`vsr-ring-${i}`, { diameter: 2.2 + i * 1.4, thickness: 0.11, tessellation: 24 }, scene);
      r.material = i === 1 ? this.goldMat : this.voidMat;
      r.position.set(focus.x, focus.y, focus.z);
      r.rotation.set(i * 0.9, i * 1.2, i * 0.6);
      r.isPickable = false;
      rings.push(r);
    }

    this.vectorBeam = {
      origin: clone(start),
      focus: clone(focus),
      direction: dir,
      age: 0,
      duration: 1.85,
      beamMesh,
      coreMesh,
      rings,
      damageTick: 0,
    };

    audio.play(SOUNDS.vectorCharge);
    audio.play(SOUNDS.vectorBeam);
    player.kick(-0.08, 0, 4.5);
    this.flashNotice('VECTOR STATE RAY — SPACETIME COLLAPSE');
    for (const fn of this.events.onVectorFire) fn();
  }

  private tickVectorBeam(dt: number): void {
    const vb = this.vectorBeam;
    if (!vb) return;
    vb.age += dt;
    vb.damageTick += dt;

    // Animate singularity core & counter-rotating spacetime rings
    const pulse = 1.0 + Math.sin(vb.age * 24) * 0.25;
    const shrink = vb.age > vb.duration - 0.35 ? Math.max(0.1, (vb.duration - vb.age) / 0.35) : 1.0;
    vb.coreMesh.scaling.setAll(pulse * shrink);
    vb.beamMesh.scaling.set(0.85 + Math.sin(vb.age * 30) * 0.35, 1, 0.85 + Math.sin(vb.age * 30) * 0.35);
    vb.rings.forEach((r, i) => {
      r.rotation.x += dt * (4.5 + i * 2.2) * (i % 2 === 0 ? 1 : -1);
      r.rotation.y += dt * (3.8 + i * 1.7);
      const s = (1.15 - (vb.age / vb.duration) * 0.45) * (0.9 + Math.sin(vb.age * 18 + i) * 0.15);
      r.scaling.setAll(Math.max(0.15, s));
    });

    // Pull EVERY living enemy within 14 m toward the beam/singularity and slow them in time dilation!
    const doDamage = vb.damageTick >= 0.14;
    if (doDamage) vb.damageTick = 0;

    for (const agent of this.combat.enemies.agents) {
      if (agent.deadFor !== null) continue;
      const pos = agent.body.motion.position;
      const center = vec3(pos.x, pos.y + 0.9, pos.z);
      // Closest point along beam segment [origin, focus]
      const seg = sub(vb.focus, vb.origin);
      const segLenSq = Math.max(1e-4, dot(seg, seg));
      const t = clamp(dot(sub(center, vb.origin), seg) / segLenSq, 0, 1);
      const attract = addScaled(vb.origin, seg, t);
      const toAttract = sub(attract, center);
      const dist = lengthOf(toAttract);
      if (dist > 14.5) continue;

      const strength = clamp(1 - dist / 14.5, 0.15, 1.0);
      const pullDir = dist > 0.15 ? normalize(toAttract) : vec3(0, 0, 0);

      // Slow enemy movement (time dilation) and drag directly into the spacetime ray!
      agent.body.motion.velocity.x = agent.body.motion.velocity.x * 0.18 + pullDir.x * (9.5 * strength);
      agent.body.motion.velocity.z = agent.body.motion.velocity.z * 0.18 + pullDir.z * (9.5 * strength);
      agent.attacking = false;

      // Gently nudge position inward so even stationary enemies visibly get sucked into the beam
      if (dist > 0.7) {
        const nextPos = vec3(pos.x + pullDir.x * 5.2 * strength * dt, pos.y, pos.z + pullDir.z * 5.2 * strength * dt);
        const blocked = this.parts.collision.traceBox(
          vec3(pos.x, pos.y + 0.9, pos.z),
          vec3(nextPos.x, nextPos.y + 0.9, nextPos.z),
          vec3(0.38, 0.85, 0.38),
          { mask: 1 | 2 },
        );
        if (!blocked.collider) {
          pos.x = nextPos.x;
          pos.z = nextPos.z;
        }
      }

      if (doDamage && dist < 8.5) {
        this.combat.damage.apply(agent.entity.id, {
          amount: 24 * strength + 8,
          type: 'spacetime',
          sourceId: this.parts.player.entity.id,
          point: center,
        });
        if (Math.random() < 0.45) {
          this.combat.effects.tracer(center, attract, '#ffd868', 0.08);
        }
      }
    }

    if (vb.age >= vb.duration) {
      // Final spacetime implosion detonation!
      this.combat.damage.applyRadial(
        this.parts.collision,
        vb.focus,
        9.0,
        { amount: 280, type: 'spacetime', sourceId: this.parts.player.entity.id },
        this.parts.player.entity.id,
      );
      this.combat.effects.blast(vb.focus, 6.8, '#b45cff', 0.55);
      this.combat.effects.blast(vb.focus, 3.6, '#ffd868', 0.38);
      this.parts.audio.play(SOUNDS.vectorImplode, vb.focus);
      this.clearVectorBeam();
    }
  }

  private clearVectorBeam(): void {
    if (!this.vectorBeam) return;
    this.vectorBeam.beamMesh.dispose();
    this.vectorBeam.coreMesh.dispose();
    for (const r of this.vectorBeam.rings) r.dispose();
    this.vectorBeam = null;
  }

  private activeThumperCharges() {
    return this.combat.projectiles.projectiles.filter((p) => p.spec.damageType === 'explosive' && p.ownerId === this.parts.player.entity.id);
  }

  private flashNotice(text: string): void {
    this.noticeText = text;
    this.noticeLeft = 2.4;
  }
}
