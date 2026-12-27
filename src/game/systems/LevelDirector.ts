/**
 * The rules of a level: player health, automatic doors, rooms that fill as you
 * reach them, secrets, pickups, exit, and weapon unlock caches.
 */
import {
  ColliderRef,
  CollisionLayer,
  Health,
  Team,
  Transform,
  Visual,
  boxShape,
  health,
  prismShape,
  rightFromYaw,
  transformShape,
  vec3,
  type Agent,
  type CombatFramework,
  type ConvexShape,
  type Entity,
  type FirstPersonParts,
  type ReadonlyVec3,
  type System,
  type Vec3,
} from '../../../engine';
import type { WeaponId } from '../assets';
import { SOUNDS } from '../content';
import type { DoorDef, LevelScript, PickupDef } from '../levels/walsenburg';
import type { ArsenalSnapshot, ArsenalSystem } from './ArsenalSystem';
import type { TownieSystem } from './TownieSystem';

export interface LevelStats { seconds: number; kills: number; totalKills: number; secrets: number; totalSecrets: number }
export interface HudSnapshot extends LevelStats {
  health: number;
  maxHealth: number;
  magazine: number;
  magazineSize: number;
  reserve: number;
  reload: number | null;
  weapon: string;
  weaponId: WeaponId;
  objective: string;
  hostiles: number;
  god: boolean;
  arsenal: ArsenalSnapshot;
}
export type GameEvent =
  | { type: 'message'; text: string; tone: 'info' | 'secret' | 'warn' }
  | { type: 'hurt'; amount: number }
  | { type: 'hit'; killed: boolean; head: boolean }
  | { type: 'dead' }
  | { type: 'complete'; stats: LevelStats };

interface Leaf { entity: Entity; colliderId: number; shape: ConvexShape; closed: Vec3; slide: Vec3; at: Vec3 }
interface Door { def: DoorDef; leaves: Leaf[]; yaw: number; open: number; found: boolean; locked: boolean; nagged: number }
interface Room { id: string; objective: string; spawned: boolean; alive: Set<number>; total: number }
interface Pickup { def: PickupDef; entity: Entity; phase: number }

const BASE_HEALTH = 100;
const HEAD_HEIGHT = 1.36;

export class LevelDirector implements System {
  readonly id = 'level-director';
  readonly requires = ['player', 'enemies', 'arsenal'];
  god = false;
  private readonly listeners = new Set<(event: GameEvent) => void>();
  private readonly doors: Door[] = [];
  private readonly rooms = new Map<string, Room>();
  private pickups: Pickup[] = [];
  private objective = '';
  private seconds = 0;
  private kills = 0;
  private secrets = 0;
  private headShot = false;
  private fallen = false;
  private finished = false;
  private exitNag = 0;
  private ready = false;
  private forceOpen = false;
  private readonly unsubscribe: (() => void)[] = [];

  constructor(
    private readonly parts: FirstPersonParts,
    private readonly combat: CombatFramework,
    private readonly townies: TownieSystem,
    private readonly arsenal: ArsenalSystem,
    private readonly script: LevelScript,
  ) {}

  subscribe(listener: (event: GameEvent) => void): () => void {
    this.listeners.add(listener);
    return () => this.listeners.delete(listener);
  }

  initialize(): void {
    const { player, world, audio } = this.parts;
    const { damage, enemies, feedback } = this.combat;
    player.entity.set(Health, health(BASE_HEALTH)).set(Team, 'player');
    damage.setModifier('god-mode', (amount, _info, target) => (this.god && target === player.entity ? 0 : amount));
    damage.setModifier('head-shot', (amount, info, target) => {
      const feet = target.get(Transform)?.position.y;
      const head = target.tags.has('enemy') && info.type !== 'melee' && info.type !== 'explosive' && info.type !== 'spacetime'
        && !!info.point && feet !== undefined && info.point.y - feet > HEAD_HEIGHT;
      if (info.sourceId === player.entity.id) this.headShot = head;
      return head ? amount * 2.2 : amount;
    });
    this.unsubscribe.push(
      world.onLevelLoaded.subscribe(() => this.setup()),
      damage.onDeath.subscribe(({ targetId }) => {
        if (targetId === player.entity.id) this.fallen = true;
      }),
      enemies.onKilled.subscribe((agent) => this.onKilled(agent)),
      feedback.onPlayerHit.subscribe(({ killed }) => this.emit({ type: 'hit', killed, head: this.headShot })),
      feedback.onPlayerHurt.subscribe(({ amount }) => {
        if (amount <= 0) return;
        audio.play(SOUNDS.playerHurt);
        this.emit({ type: 'hurt', amount });
      }),
    );
  }

  fixedUpdate(dt: number): void {
    if (!this.ready || this.finished) return;
    this.seconds += dt;
    const at = this.parts.player.position;
    if (this.fallen) {
      this.fallen = false;
      this.finished = true;
      this.emit({ type: 'dead' });
      return;
    }
    this.updateDoors(at, dt);
    this.updatePickups(at, dt);
    this.updateExit(at, dt);
  }

  dispose(): void {
    for (const unsubscribe of this.unsubscribe.splice(0)) unsubscribe();
    this.combat.damage.removeModifier('god-mode');
    this.combat.damage.removeModifier('head-shot');
    this.listeners.clear();
  }

  snapshot(): HudSnapshot {
    const vitals = this.parts.player.entity.get(Health);
    const { controller } = this.combat.weapons;
    const ammo = controller.ammo;
    return {
      ...this.stats(),
      health: Math.max(0, Math.ceil(vitals?.current ?? 0)),
      maxHealth: vitals?.max ?? BASE_HEALTH,
      magazine: ammo?.magazine ?? 0,
      magazineSize: controller.current.ammo?.magazine ?? 0,
      reserve: ammo?.reserve ?? 0,
      reload: controller.reloadProgress,
      weapon: controller.current.name,
      weaponId: controller.current.id as WeaponId,
      objective: this.objective,
      hostiles: this.combat.enemies.agents.filter((agent) => agent.deadFor === null).length,
      god: this.god,
      arsenal: this.arsenal.snapshot(),
    };
  }

  // ---- developer tools
  killAll(): void {
    for (const agent of this.combat.enemies.agents) this.combat.damage.apply(agent.entity.id, { amount: 99999, type: 'developer' });
  }

  heal(): void {
    const vitals = this.parts.player.entity.get(Health);
    if (vitals) vitals.current = vitals.max;
  }

  giveAllWeapons(): void {
    this.arsenal.unlockAll();
    this.say('DEV — all 10 weapons unlocked & refilled (keys 1–0)', 'secret');
  }

  openEverything(): void {
    this.forceOpen = true;
    this.say('DEV — every door and secret wall is open', 'warn');
  }

  complete(): void {
    if (this.finished) return;
    this.finished = true;
    this.parts.audio.play(SOUNDS.exit);
    this.emit({ type: 'complete', stats: this.stats() });
  }

  // ---- setup
  private setup(): void {
    const { script } = this;
    this.combat.enemies.buildNavigation(script.nav);
    for (const def of script.rooms) this.rooms.set(def.id, { id: def.id, objective: def.objective, spawned: false, alive: new Set(), total: def.spawns.length });
    for (const def of script.doors) this.doors.push(this.createDoor(def));
    this.pickups = script.pickups.map((def) => this.createPickup(def));
    this.spawnRoom(script.startRoom);
    this.ready = true;
  }

  private createDoor(def: DoorDef): Door {
    const { entities, collision } = this.parts;
    const yaw = ((def.yaw ?? 0) * Math.PI) / 180;
    const secret = def.kind === 'secret';
    const locked = !!def.lock;
    const material = def.material ?? (locked ? 'doorLocked' : 'door');
    const along = rightFromYaw(yaw);
    const leaves: Leaf[] = [];
    const addLeaf = (center: Vec3, size: Vec3, slide: Vec3): void => {
      const shape = boxShape(size);
      const entity = entities.create(`door ${def.id}`, ['door']);
      const colliderId = collision.add(transformShape(shape, center, yaw), { layer: CollisionLayer.World, name: `door ${def.id}`, entityId: entity.id });
      entity.set(Transform, { position: center, yaw }).set(Visual, { shape, material, dynamic: true }).set(ColliderRef, { colliderId, localShape: shape });
      leaves.push({ entity, colliderId, shape, closed: center, slide, at: center });
    };
    if (secret) {
      addLeaf(vec3(def.position.x, def.position.y, def.position.z), vec3(def.width, def.height, 0.5), vec3(0, -(def.height + 0.1), 0));
    } else {
      const half = def.width / 2;
      for (const side of [-1, 1]) {
        const center = vec3(def.position.x + along.x * side * half * 0.5, def.position.y, def.position.z + along.z * side * half * 0.5);
        addLeaf(center, vec3(half, def.height, 0.26), vec3(along.x * side * (half - 0.07), 0, along.z * side * (half - 0.07)));
      }
    }
    return { def, leaves, yaw, open: 0, found: false, locked, nagged: 0 };
  }

  private createPickup(def: PickupDef): Pickup {
    const special = def.kind === 'cache' || def.kind === 'weapon';
    const shape = special ? boxShape(vec3(0.46, 0.26, 0.26)) : prismShape({ sides: 8, height: 0.34, bottomRadius: 0.12, topRadius: 0.06 });
    const entity = this.parts.entities.create(`pickup ${def.id}`, ['pickup']);
    entity.set(Transform, { position: vec3(def.position.x, def.position.y + 0.4, def.position.z), yaw: 0 });
    entity.set(Visual, { shape, material: special ? 'pickupCache' : 'pickupHealth', dynamic: true });
    return { def, entity, phase: Math.random() * 6 };
  }

  private spawnRoom(id: string): void {
    const room = this.rooms.get(id);
    const def = this.script.rooms.find((candidate) => candidate.id === id);
    if (!room || !def || room.spawned) return;
    room.spawned = true;
    def.spawns.forEach((spawn, idx) => {
      const agent = this.combat.enemies.spawn(spawn);
      // Stagger A* repath timers so enemies in a newly opened room never pathfind on the exact same tick!
      agent.repathIn = 0.09 * idx;
      this.townies.adopt(agent);
      room.alive.add(agent.entity.id);
    });
    this.objective = room.objective;
  }

  private cleared(id: string | undefined): boolean {
    if (!id) return true;
    const room = this.rooms.get(id);
    return !!room && room.spawned && room.alive.size === 0;
  }

  private onKilled(agent: Agent): void {
    this.kills++;
    for (const room of this.rooms.values()) {
      if (!room.alive.delete(agent.entity.id) || room.alive.size > 0) continue;
      if (room.id === this.script.exit.requiresClear) this.objective = this.script.exit.objective;
    }
  }

  // ---- per tick
  private updateDoors(at: ReadonlyVec3, dt: number): void {
    const { collision, audio } = this.parts;
    const agents = this.combat.enemies.agents;
    for (const door of this.doors) {
      const { def } = door;
      const dx = at.x - def.position.x;
      const dz = at.z - def.position.z;
      const distance = Math.hypot(dx, dz);
      const level = Math.abs(at.y - def.position.y) < 2.5;
      const secret = def.kind === 'secret';

      if (door.locked && (this.cleared(def.lock) || this.forceOpen)) {
        door.locked = false;
        for (const leaf of door.leaves) leaf.entity.set(Visual, { shape: leaf.shape, material: 'door', dynamic: true });
        if (!this.forceOpen) this.say('The back door unseals', 'info');
        audio.play(SOUNDS.doorOpen, def.position);
      }
      if (def.opensRoom && !door.locked && distance < 11) this.spawnRoom(def.opensRoom);

      let wanted = false;
      if (secret) {
        if (!door.found && ((distance < 1.55 && level) || this.forceOpen)) {
          door.found = true;
          this.secrets++;
          audio.play(SOUNDS.secret);
          this.say(def.message ?? 'SECRET FOUND', 'secret');
        }
        wanted = door.found;
      } else if (door.locked) {
        door.nagged -= dt;
        if (distance < 2.6 && level && door.nagged <= 0) {
          door.nagged = 4;
          audio.play(SOUNDS.doorLocked, def.position);
          this.say('Sealed — clear the room first', 'warn');
        }
      } else {
        wanted = this.forceOpen || (distance < 3.6 && level) ||
          agents.some((agent) => agent.deadFor === null && Math.hypot(agent.body.motion.position.x - def.position.x, agent.body.motion.position.z - def.position.z) < 2.4);
      }

      const target = wanted ? 1 : 0;
      if (door.open === target) continue;
      if (door.open === 0 || door.open === 1) audio.play(SOUNDS.doorOpen, def.position);
      const rate = dt / (secret ? 1.7 : 0.42);
      door.open = target > door.open ? Math.min(1, door.open + rate) : Math.max(0, door.open - rate);
      const eased = door.open * door.open * (3 - 2 * door.open);
      for (const leaf of door.leaves) {
        const next = vec3(leaf.closed.x + leaf.slide.x * eased, leaf.closed.y + leaf.slide.y * eased, leaf.closed.z + leaf.slide.z * eased);
        leaf.entity.set(Transform, { position: next, yaw: door.yaw, previous: { position: leaf.at, yaw: door.yaw } });
        leaf.at = next;
        collision.update(leaf.colliderId, transformShape(leaf.shape, next, door.yaw));
      }
    }
  }

  private updatePickups(at: ReadonlyVec3, dt: number): void {
    const vitals = this.parts.player.entity.get(Health);
    this.pickups = this.pickups.filter((pickup) => {
      const { def, entity } = pickup;
      pickup.phase += dt;
      const previous = entity.get(Transform)!;
      const position = vec3(def.position.x, def.position.y + 0.42 + Math.sin(pickup.phase * 2.2) * 0.07, def.position.z);
      entity.set(Transform, { position, yaw: pickup.phase * 1.6, previous: { position: previous.position, yaw: previous.yaw } });
      const near = Math.hypot(at.x - def.position.x, at.z - def.position.z) < 1.05 && Math.abs(at.y - def.position.y) < 1.6;
      if (!near || !vitals) return true;

      if (def.kind === 'weapon' && def.weaponId) {
        this.arsenal.unlockWeapon(def.weaponId as WeaponId, this.arsenal.campaignProgression);
        this.combat.weapons.controller.refill();
        this.parts.audio.play(SOUNDS.secret);
        this.say(def.message ?? 'Weapon acquired', 'secret');
        this.parts.entities.destroy(entity.id);
        return false;
      }

      if (def.kind === 'cache') {
        vitals.max = Math.max(vitals.max, 150);
        if (def.weaponId) this.arsenal.unlockWeapon(def.weaponId as WeaponId, this.arsenal.campaignProgression);
      } else if (vitals.current >= vitals.max) {
        return true;
      }
      vitals.current = Math.min(vitals.max, vitals.current + def.amount);
      this.parts.audio.play(SOUNDS.pickup);
      this.say(def.message ?? `Miner's tonic  +${def.amount}`, def.kind === 'cache' ? 'secret' : 'info');
      this.parts.entities.destroy(entity.id);
      return false;
    });
  }

  private updateExit(at: ReadonlyVec3, dt: number): void {
    const { exit } = this.script;
    this.exitNag -= dt;
    if (Math.hypot(at.x - exit.position.x, at.z - exit.position.z) > exit.radius || Math.abs(at.y - exit.position.y) > 2) return;
    if (this.cleared(exit.requiresClear)) {
      this.complete();
    } else if (this.exitNag <= 0) {
      this.exitNag = 4;
      this.say('The cage is locked out while hostiles are up', 'warn');
    }
  }

  private stats(): LevelStats {
    let totalKills = 0;
    for (const room of this.rooms.values()) totalKills += room.total;
    return { seconds: this.seconds, kills: this.kills, totalKills, secrets: this.secrets, totalSecrets: this.script.doors.filter((door) => door.kind === 'secret').length };
  }

  private say(text: string, tone: 'info' | 'secret' | 'warn'): void {
    this.emit({ type: 'message', text, tone });
  }

  private emit(event: GameEvent): void {
    for (const listener of this.listeners) listener(event);
  }
}
