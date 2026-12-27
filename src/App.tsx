import { useCallback, useEffect, useRef, useState } from "react";
import { ARSENAL, PLANETS, type PlanetInfo } from "./game/content";
import { startGame, type Game, type PerfSnapshot } from "./game/game";
import { walsenburg } from "./game/levels/walsenburg";
import { StarMap, type PlanetStatus } from "./game/starmap";
import type { GameEvent, HudSnapshot, LevelStats } from "./game/systems/LevelDirector";

type Quality = "low" | "medium" | "high" | "ultra";
interface Save {
  cleared: Record<string, number>;
  devMode: boolean;
  fullArsenal: boolean;
  showPerf: boolean;
  sensitivity: number;
  fov: number;
  quality: Quality;
}
type Phase = "loading" | "ready" | "running" | "paused" | "dead" | "complete" | "error";
interface Toast { id: number; text: string; tone: "info" | "secret" | "warn" }

const SAVE_KEY = "ethics-of-war-1.save";
const DEFAULT_SAVE: Save = {
  cleared: {},
  devMode: false,
  fullArsenal: true,
  showPerf: false,
  sensitivity: 1,
  fov: 78,
  quality: "medium",
};

function loadSave(): Save {
  try {
    return { ...DEFAULT_SAVE, ...JSON.parse(localStorage.getItem(SAVE_KEY) ?? "{}") };
  } catch {
    return DEFAULT_SAVE;
  }
}

function statusOf(planet: PlanetInfo, save: Save): PlanetStatus {
  if (planet.campaign === "none") return "off-route";
  if ((save.cleared[planet.id] ?? 0) >= planet.levels) return "done";
  if (!planet.requires) return "open";
  const gate = PLANETS.find((p) => p.id === planet.requires)!;
  return (save.cleared[gate.id] ?? 0) >= gate.levels ? "open" : "locked";
}

const clock = (seconds: number) => `${Math.floor(seconds / 60)}:${String(Math.floor(seconds % 60)).padStart(2, "0")}`;
const toggleFullscreen = () => {
  if (document.fullscreenElement) void document.exitFullscreen();
  else void document.documentElement.requestFullscreen().catch(() => {});
};

const btn = "eow-btn px-4 py-2 text-xs sm:text-sm font-bold uppercase tracking-[0.18em] border transition-colors cursor-pointer";
const btnPrimary = `${btn} border-amber-400 bg-amber-500/90 text-stone-950 hover:bg-amber-300`;
const btnGhost = `${btn} border-stone-500/70 bg-stone-900/70 text-stone-200 hover:border-amber-400 hover:text-amber-200`;

export default function App() {
  const [save, setSave] = useState<Save>(loadSave);
  const [screen, setScreen] = useState<"title" | "map" | "game">("title");
  const [options, setOptions] = useState(false);
  const [hovered, setHovered] = useState<string | null>(null);
  const [selected, setSelected] = useState<string | null>("earth");
  const [phase, setPhase] = useState<Phase>("loading");
  const [label, setLabel] = useState("");
  const [toasts, setToasts] = useState<Toast[]>([]);
  const [stats, setStats] = useState<LevelStats | null>(null);
  const [hurt, setHurt] = useState(0);
  const [hit, setHit] = useState<{ key: number; killed: boolean; head: boolean } | null>(null);
  const [fullscreen, setFullscreen] = useState(false);
  const [god, setGod] = useState(false);

  const mapCanvas = useRef<HTMLCanvasElement>(null);
  const mapLabels = useRef<HTMLDivElement>(null);
  const map = useRef<StarMap | null>(null);
  const host = useRef<HTMLDivElement>(null);
  const game = useRef<Game | null>(null);
  const toastId = useRef(0);

  useEffect(() => {
    try {
      localStorage.setItem(SAVE_KEY, JSON.stringify(save));
    } catch {
      /* private mode */
    }
    map.current?.setStatus(Object.fromEntries(PLANETS.map((p) => [p.id, statusOf(p, save)])));
  }, [save]);

  useEffect(() => {
    const starMap = new StarMap(mapCanvas.current!, mapLabels.current!, { onHover: setHovered, onPick: setSelected });
    starMap.setStatus(Object.fromEntries(PLANETS.map((p) => [p.id, statusOf(p, loadSave())])));
    map.current = starMap;
    const onFullscreen = () => setFullscreen(!!document.fullscreenElement);
    const onKey = (event: KeyboardEvent) => {
      if (event.altKey && event.key === "Enter") {
        event.preventDefault();
        toggleFullscreen();
      } else if (event.code === "KeyP" && !event.ctrlKey && !event.metaKey) {
        setSave((s) => ({ ...s, showPerf: !s.showPerf }));
      }
    };
    document.addEventListener("fullscreenchange", onFullscreen);
    window.addEventListener("keydown", onKey);
    return () => {
      document.removeEventListener("fullscreenchange", onFullscreen);
      window.removeEventListener("keydown", onKey);
      starMap.dispose();
      map.current = null;
    };
  }, []);

  useEffect(() => map.current?.select(screen === "map" ? selected : null), [selected, screen]);
  useEffect(() => map.current?.setActive(screen !== "game"), [screen]);
  useEffect(() => map.current?.setView(screen === "title" ? "title" : "map"), [screen]);

  const toast = useCallback((text: string, tone: Toast["tone"]) => {
    const id = ++toastId.current;
    setToasts((list) => [...list.slice(-2), { id, text, tone }]);
    window.setTimeout(() => setToasts((list) => list.filter((t) => t.id !== id)), tone === "secret" ? 7500 : 4200);
  }, []);

  const closeGame = useCallback(() => {
    game.current?.dispose();
    game.current = null;
    if (host.current) host.current.innerHTML = "";
  }, []);

  const deploy = useCallback(async (settings: Save) => {
    closeGame();
    setScreen("game");
    setPhase("loading");
    setLabel("Starting the Ethics I Engine");
    setToasts([]);
    setStats(null);
    setGod(false);
    await new Promise((resolve) => requestAnimationFrame(() => requestAnimationFrame(resolve)));
    try {
      const started = await startGame(
        host.current!,
        walsenburg,
        {
          devMode: settings.devMode,
          fullArsenal: settings.fullArsenal,
          sensitivity: settings.sensitivity,
          fieldOfView: settings.fov,
          quality: settings.quality,
        },
        setLabel,
      );
      game.current = started;
      (window as unknown as { __eow?: Game }).__eow = started;
      started.subscribe((event: GameEvent) => {
        if (event.type === "message") toast(event.text, event.tone);
        else if (event.type === "hurt") setHurt((n) => n + 1);
        else if (event.type === "hit") setHit({ key: performance.now(), killed: event.killed, head: event.head });
        else if (event.type === "dead") {
          setPhase("dead");
          started.pause();
        } else if (event.type === "complete") {
          setStats(event.stats);
          setPhase("complete");
          started.pause();
          setSave((s) => ({ ...s, cleared: { ...s.cleared, earth: Math.max(s.cleared.earth ?? 0, 1) } }));
        }
      });
      started.onRunning((running) =>
        setPhase((p) => (p === "dead" || p === "complete" || p === "error" ? p : running ? "running" : p === "running" ? "paused" : p)),
      );
      setPhase("ready");
    } catch (error) {
      console.error(error);
      setLabel(error instanceof Error ? error.message : String(error));
      setPhase("error");
    }
  }, [closeGame, toast]);

  const play = useCallback(() => void game.current?.play(), []);
  const quit = useCallback(() => {
    closeGame();
    setScreen("map");
  }, [closeGame]);
  const update = (changes: Partial<Save>) => setSave((s) => ({ ...s, ...changes }));

  const focus = PLANETS.find((p) => p.id === (hovered ?? selected));
  const focusStatus = focus ? statusOf(focus, save) : null;
  const inGame = screen === "game";

  const settingsPanel = (
    <div className="grid gap-3 text-left text-sm text-stone-300">
      <label className="flex items-center justify-between gap-4">
        <span>Look sensitivity <b className="text-amber-300">{save.sensitivity.toFixed(2)}×</b></span>
        <input type="range" min={0.3} max={2.5} step={0.05} value={save.sensitivity} className="w-40 accent-amber-400"
          onChange={(e) => { const v = Number(e.target.value); update({ sensitivity: v }); game.current?.setSensitivity(v); }} />
      </label>
      <label className="flex items-center justify-between gap-4">
        <span>Field of view <b className="text-amber-300">{save.fov}°</b> <i className="text-stone-500">(next deploy)</i></span>
        <input type="range" min={60} max={100} step={1} value={save.fov} className="w-40 accent-amber-400" onChange={(e) => update({ fov: Number(e.target.value) })} />
      </label>
      <label className="flex items-center justify-between gap-4">
        <span>Graphics <i className="text-stone-500">(next deploy)</i></span>
        <select value={save.quality} onChange={(e) => update({ quality: e.target.value as Quality })} className="w-40 border border-stone-600 bg-stone-900 px-2 py-1 text-stone-100">
          {(["low", "medium", "high", "ultra"] as const).map((q) => <option key={q} value={q}>{q}</option>)}
        </select>
      </label>
      <div className="flex flex-wrap gap-2 pt-1">
        <button className={btnGhost} onClick={toggleFullscreen}>{fullscreen ? "Exit full screen" : "Full screen"} <span className="text-stone-500">Alt+Enter</span></button>
        <button className={save.fullArsenal ? btnPrimary : btnGhost} onClick={() => update({ fullArsenal: !save.fullArsenal })}>
          Arsenal: {save.fullArsenal ? "All 10 (1–0)" : "Campaign drops"}
        </button>
        <button className={save.showPerf ? btnPrimary : btnGhost} onClick={() => update({ showPerf: !save.showPerf })}>
          Perf monitor [P]: {save.showPerf ? "on" : "off"}
        </button>
        <button className={save.devMode ? btnPrimary : btnGhost} onClick={() => update({ devMode: !save.devMode })}>
          Dev mode: {save.devMode ? "on" : "off"}
        </button>
      </div>
    </div>
  );

  return (
    <div className="eow-root fixed inset-0 overflow-hidden bg-[#04050b] text-stone-100 select-none">
      <canvas ref={mapCanvas} className={`absolute inset-0 h-full w-full outline-none ${inGame ? "invisible" : ""}`} />
      <div ref={mapLabels} className={`pointer-events-none absolute inset-0 overflow-hidden ${screen === "map" ? "" : "hidden"}`} />
      <div ref={host} className={`absolute inset-0 ${inGame ? "" : "hidden"}`} />

      {screen === "title" && (
        <div className="absolute inset-0 flex flex-col items-center justify-center bg-gradient-to-b from-black/70 via-black/25 to-black/80 px-6 text-center">
          <div className="text-xs font-bold uppercase tracking-[0.5em] text-amber-400/90">Confluence Foundry presents</div>
          <h1 className="eow-display mt-3 text-6xl leading-none text-stone-100 drop-shadow-[0_4px_0_rgba(0,0,0,0.6)] sm:text-8xl">ETHICS <span className="text-amber-500">OF</span> WAR</h1>
          <div className="eow-display mt-2 text-2xl tracking-[0.35em] text-rose-500 sm:text-3xl">I · SOLAR SYSTEM</div>
          <p className="mt-5 max-w-xl text-sm leading-relaxed text-stone-300">A digital person in a silicon carbide chassis. It started under Walsenburg. It ends on Pluto.</p>
          <div className="mt-8 flex flex-wrap justify-center gap-3">
            <button className={btnPrimary} onClick={() => setScreen("map")}>Open the star map</button>
            <button className={btnGhost} onClick={() => void deploy(save)}>Deploy: Earth 1</button>
            <button className={btnGhost} onClick={() => setOptions((o) => !o)}>Options</button>
          </div>
          {options && <div className="mt-6 w-full max-w-lg border border-stone-600/70 bg-stone-950/85 p-5">{settingsPanel}</div>}
          <div className="absolute bottom-5 text-[11px] uppercase tracking-[0.26em] text-stone-500">
            Ethics I Engine 0.2.0 · Silicon Carbide chassis hands · All 10 weapons (1–0) · Optimized Townie · Perf monitor [P]
          </div>
        </div>
      )}

      {screen === "map" && (
        <>
          <div className="pointer-events-none absolute left-6 top-5">
            <div className="eow-display text-4xl text-stone-100">STAR MAP</div>
            <div className="mt-1 text-xs uppercase tracking-[0.3em] text-amber-400/80">Hover a world for its briefing · click to hold it</div>
            <div className="mt-1 text-[11px] uppercase tracking-[0.25em] text-stone-500">Route: Earth → Mars → Jupiter → Saturn → Uranus → Neptune → Pluto</div>
            <button className={`${btnGhost} pointer-events-auto mt-4`} onClick={() => setScreen("title")}>← Title</button>
          </div>
          {focus && focusStatus && (
            <aside className="absolute right-5 top-5 max-h-[calc(100%-8.5rem)] w-[min(360px,calc(100%-2.5rem))] overflow-y-auto border border-stone-600/70 bg-stone-950/85 p-5 backdrop-blur-sm">
              <div className="flex items-baseline justify-between gap-3">
                <h2 className="eow-display text-4xl text-stone-100">{focus.name.toUpperCase()}</h2>
                <span className={`border px-2 py-0.5 text-[11px] font-bold uppercase tracking-widest ${focusStatus === "open" ? "border-amber-400 text-amber-300" : focusStatus === "done" ? "border-emerald-400 text-emerald-300" : "border-stone-600 text-stone-400"}`}>
                  {focusStatus === "open" ? "Unlocked" : focusStatus === "done" ? "Cleared" : focusStatus === "locked" ? "Locked" : "Off route"}
                </span>
              </div>
              <div className="mt-1 text-sm font-bold uppercase tracking-[0.2em] text-rose-400">{focus.tagline}</div>
              <p className="mt-3 text-xs uppercase tracking-wider text-stone-500">The world</p>
              <p className="text-sm leading-relaxed text-stone-300">{focus.world}</p>
              <p className="mt-3 text-xs uppercase tracking-wider text-stone-500">What is going on</p>
              <p className="text-sm leading-relaxed text-stone-200">{focus.story}</p>
              {focus.campaign !== "none" && (
                <div className="mt-3 grid grid-cols-2 gap-x-4 gap-y-1 text-sm">
                  <div><span className="text-stone-500">Levels </span><b className="text-amber-300">{save.cleared[focus.id] ?? 0} / {focus.levels}</b>{focus.campaign === "optional" && <span className="text-rose-400"> optional</span>}</div>
                  <div><span className="text-stone-500">Arsenal </span><b className="text-stone-200">{ARSENAL.filter((w) => w.found.includes(focus.name.replace("The ", ""))).map((w) => w.slot).join(" · ") || "—"}</b></div>
                  <div className="col-span-2"><span className="text-stone-500">Boss </span><b className="text-stone-200">{focus.boss}</b></div>
                </div>
              )}
              {focusStatus === "locked" && <p className="mt-3 border-l-2 border-stone-600 pl-3 text-sm text-stone-400">Locked until {PLANETS.find((p) => p.id === focus.requires)?.name} is cleared.</p>}
              {focus.id === "earth" && (
                <>
                  <button className={`${btnPrimary} mt-4 w-full`} onClick={() => void deploy(save)}>Deploy — Main Street</button>
                  <ol className="mt-3 grid grid-cols-2 gap-x-3 text-xs text-stone-500">
                    {focus.levelNames?.map((name, i) => (
                      <li key={name} className={i === 0 ? "font-bold text-amber-300" : ""}>{String(i + 1).padStart(2, "0")} {name}{i === 0 && (save.cleared.earth ?? 0) > 0 ? " ✓" : ""}</li>
                    ))}
                  </ol>
                  <p className="mt-2 text-[11px] text-stone-600">All 10 weapons are built in Blender & playable now (keys 1–0).</p>
                </>
              )}
            </aside>
          )}
          <div className="absolute inset-x-5 bottom-4">
            <div className="mb-1 text-[11px] uppercase tracking-[0.3em] text-amber-400/80">Arsenal · keys 1–0 · all 10 weapons built & playable</div>
            <div className="grid grid-cols-5 gap-1.5 lg:grid-cols-10">
              {ARSENAL.map((weapon) => (
                <div key={weapon.slot} title={`${weapon.mechanics}\nFound: ${weapon.found}`} className="border border-amber-400/60 bg-stone-950/80 px-2 py-1.5 hover:border-amber-300">
                  <div className="flex items-baseline justify-between">
                    <span className="eow-display text-xl text-amber-400">{weapon.slot}</span>
                    <span className="text-[9px] uppercase tracking-widest text-emerald-400">{weapon.role}</span>
                  </div>
                  <div className="truncate text-xs font-bold text-stone-100">{weapon.name}</div>
                  <div className="truncate text-[10px] text-stone-500">{weapon.found}</div>
                </div>
              ))}
            </div>
          </div>
        </>
      )}

      {inGame && (
        <div className="pointer-events-none absolute inset-0">
          {phase === "running" && game.current && (
            <PlayHud game={game.current} toasts={toasts} hurt={hurt} hit={hit} dev={game.current.devMode} showPerf={save.showPerf} />
          )}

          {(phase === "loading" || phase === "error") && (
            <Panel>
              <div className="eow-display text-4xl text-stone-100">{walsenburg.title}</div>
              <div className="mt-1 text-xs uppercase tracking-[0.3em] text-amber-400">{walsenburg.subtitle}</div>
              <div className={`mt-6 text-sm ${phase === "error" ? "text-rose-400" : "text-stone-300"}`}>{phase === "error" ? `Could not start: ${label}` : `${label}…`}</div>
              {phase === "loading" && <div className="eow-bar mx-auto mt-4 h-1 w-64 bg-stone-800"><div className="h-full w-1/3 bg-amber-400" /></div>}
              {phase === "error" && <button className={`${btnGhost} mt-5`} onClick={quit}>Back to the star map</button>}
            </Panel>
          )}

          {phase === "ready" && (
            <Panel onClick={play}>
              <div className="text-xs uppercase tracking-[0.3em] text-amber-400">{walsenburg.subtitle}</div>
              <div className="eow-display mt-1 text-5xl text-stone-100">{walsenburg.title}</div>
              <p className="mx-auto mt-3 max-w-md text-sm text-stone-300">
                Silicon Carbide chassis active. Keys <b>1–0</b> cycle all 10 weapons. On the <b>Daisy Powerline 880 [3]</b>: press <b>R</b> to seat a lead pellet (5.0 s), then <b>RMB / E</b> to pump 3–10×!
              </p>
              <div className="eow-pulse mt-6 text-lg font-bold uppercase tracking-[0.3em] text-amber-300">Click to deploy</div>
              <div className="mx-auto mt-6 grid max-w-lg grid-cols-2 gap-x-6 gap-y-1 text-left text-xs text-stone-400">
                <span><b className="text-stone-200">W A S D</b> move · <b className="text-stone-200">Shift</b> sprint</span>
                <span><b className="text-stone-200">LMB</b> fire · <b className="text-stone-200">RMB / E</b> pump / detonate</span>
                <span><b className="text-stone-200">1–9, 0</b> select weapon · <b className="text-stone-200">Wheel</b> cycle</span>
                <span><b className="text-stone-200">R</b> reload / load lead pellet</span>
                <span><b className="text-stone-200">Space</b> jump · <b className="text-stone-200">C</b> crouch/slide</span>
                <span><b className="text-stone-200">P</b> perf monitor · <b className="text-stone-200">Esc</b> pause · <b className="text-stone-200">Alt+Enter</b> FS</span>
              </div>
            </Panel>
          )}

          {phase === "paused" && (
            <Panel>
              <div className="eow-display text-5xl text-stone-100">PAUSED</div>
              <div className="mt-5 flex flex-wrap justify-center gap-2">
                <button className={btnPrimary} onClick={play}>Resume</button>
                <button className={btnGhost} onClick={() => void deploy(save)}>Restart level</button>
                <button className={btnGhost} onClick={quit}>Star map</button>
              </div>
              <div className="mx-auto mt-6 max-w-lg border-t border-stone-700 pt-5">{settingsPanel}</div>
              {game.current?.devMode ? (
                <div className="mx-auto mt-5 max-w-lg border border-rose-500/50 bg-rose-950/30 p-4 text-left">
                  <div className="text-xs font-bold uppercase tracking-[0.3em] text-rose-300">Dev mode</div>
                  <div className="mt-2 flex flex-wrap gap-2">
                    <button className={god ? btnPrimary : btnGhost} onClick={() => { const d = game.current!.director; d.god = !d.god; setGod(d.god); }}>God {god ? "on" : "off"}</button>
                    <button className={btnGhost} onClick={() => game.current?.director.heal()}>Heal</button>
                    <button className={btnGhost} onClick={() => game.current?.director.giveAllWeapons()}>All 10 weapons + ammo</button>
                    <button className={btnGhost} onClick={() => game.current?.director.killAll()}>Kill hostiles</button>
                    <button className={btnGhost} onClick={() => game.current?.director.openEverything()}>Open doors + secrets</button>
                    <button className={btnGhost} onClick={() => game.current?.director.complete()}>Finish level</button>
                  </div>
                  <p className="mt-3 text-xs text-stone-400">Engine tools while playing: <b>F3</b> overlay · <b>F2</b> next page · <b>F4</b> collision wireframes · <b>V</b> noclip · <b>P</b> perf monitor.</p>
                </div>
              ) : (
                save.devMode && <p className="mt-4 text-xs text-rose-300">Dev mode switches on with the next restart.</p>
              )}
            </Panel>
          )}

          {phase === "dead" && (
            <Panel tone="dead">
              <div className="eow-display text-6xl text-rose-500">CHASSIS OFFLINE</div>
              <p className="mt-2 text-sm text-stone-300">Walsenburg keeps another one.</p>
              <div className="mt-6 flex justify-center gap-2">
                <button className={btnPrimary} onClick={() => void deploy(save)}>Try again</button>
                <button className={btnGhost} onClick={quit}>Star map</button>
              </div>
            </Panel>
          )}

          {phase === "complete" && stats && (
            <Panel>
              <div className="text-xs uppercase tracking-[0.3em] text-emerald-300">Level clear · Earth 1 of 15</div>
              <div className="eow-display mt-1 text-5xl text-stone-100">{walsenburg.title}</div>
              <div className="mx-auto mt-5 grid max-w-xl grid-cols-3 gap-3">
                {[["Time", clock(stats.seconds)], ["Hollowed put down", `${stats.kills} / ${stats.totalKills}`], ["Secrets", `${stats.secrets} / ${stats.totalSecrets}`]].map(([k, v]) => (
                  <div key={k} className="border border-stone-700 bg-stone-900/70 p-3"><div className="eow-display whitespace-nowrap text-3xl text-amber-300">{v}</div><div className="text-[10px] uppercase tracking-widest text-stone-500">{k}</div></div>
                ))}
              </div>
              <p className="mx-auto mt-4 max-w-md text-sm text-stone-400">The cage drops into the No. 7 shaft. Level 2 is the next thing to build.</p>
              <div className="mt-5 flex justify-center gap-2">
                <button className={btnPrimary} onClick={quit}>Back to the star map</button>
                <button className={btnGhost} onClick={() => void deploy(save)}>Play again</button>
              </div>
            </Panel>
          )}
        </div>
      )}
    </div>
  );
}

function Panel({ children, onClick, tone }: { children: React.ReactNode; onClick?: () => void; tone?: "dead" }) {
  return (
    <div onClick={onClick} className={`pointer-events-auto absolute inset-0 flex items-center justify-center overflow-y-auto p-6 text-center ${tone === "dead" ? "bg-rose-950/70" : "bg-black/70"} ${onClick ? "cursor-pointer" : ""}`}>
      <div className="w-full max-w-2xl">{children}</div>
    </div>
  );
}

/** Isolated HUD component so polling updates never re-render the outer App shell. */
function PlayHud({
  game,
  toasts,
  hurt,
  hit,
  dev,
  showPerf,
}: {
  game: Game;
  toasts: Toast[];
  hurt: number;
  hit: { key: number; killed: boolean; head: boolean } | null;
  dev: boolean;
  showPerf: boolean;
}) {
  const [s, setS] = useState<HudSnapshot>(() => game.snapshot());
  const [perf, setPerf] = useState<PerfSnapshot | null>(null);

  useEffect(() => {
    const id = window.setInterval(() => setS(game.snapshot()), 90);
    return () => window.clearInterval(id);
  }, [game]);

  useEffect(() => {
    if (!showPerf) { setPerf(null); return; }
    setPerf(game.perf());
    const id = window.setInterval(() => setPerf(game.perf()), 250);
    return () => window.clearInterval(id);
  }, [game, showPerf]);

  const low = s.health <= 30;
  const { arsenal } = s;
  const pl = arsenal.powerline;
  const isPowerline = s.weaponId === "powerline-880";
  const slotNum = ARSENAL[arsenal.slotIndex]?.slot ?? "1";

  return (
    <>
      {hurt > 0 && <div key={hurt} className="eow-hurt absolute inset-0" />}
      {low && <div className="eow-low absolute inset-0" />}
      {hit && <div key={hit.key} className={`eow-hit absolute left-1/2 top-1/2 ${hit.killed ? "text-rose-500" : hit.head ? "text-amber-300" : "text-stone-100"}`}>✕</div>}

      {/* Top-left objective */}
      <div className="absolute left-5 top-4 max-w-md">
        <div className="text-[11px] font-bold uppercase tracking-[0.3em] text-amber-400/90">{walsenburg.subtitle} · {walsenburg.title}</div>
        <div className="eow-shadow mt-1 text-base font-bold text-stone-100">▸ {s.objective}</div>
        <div className="eow-shadow text-xs uppercase tracking-widest text-stone-400">Hostiles awake: {s.hostiles}</div>
      </div>

      {/* Top-right stats + optional live Performance Monitor */}
      <div className="eow-shadow absolute right-5 top-4 flex flex-col items-end gap-2 text-right text-xs uppercase tracking-widest text-stone-300">
        <div>
          <div>Kills <b className="text-amber-300">{s.kills}</b> / {s.totalKills}</div>
          <div>Secrets <b className="text-amber-300">{s.secrets}</b> / {s.totalSecrets}</div>
          <div>{clock(s.seconds)}</div>
          {dev && <div className="mt-1 text-rose-400">DEV{s.god ? " · GOD" : ""} · F3 overlay · V noclip</div>}
        </div>
        {perf && (
          <div className="w-64 border border-cyan-500/45 bg-stone-950/85 p-2.5 text-left font-mono text-[10px] tracking-normal text-stone-200 backdrop-blur-sm">
            <div className="flex items-baseline justify-between border-b border-stone-800 pb-1">
              <span className="font-bold uppercase tracking-widest text-cyan-300">Perf Profiler [P]</span>
              <span className={`font-bold ${perf.fps >= 50 ? "text-emerald-400" : perf.fps >= 30 ? "text-amber-300" : "text-rose-400"}`}>
                {perf.fps} FPS · {perf.frameMs.toFixed(1)} ms
              </span>
            </div>
            <div className="mt-1.5 grid grid-cols-2 gap-x-2 gap-y-0.5 text-stone-300">
              <span>Ethics I Sim:</span><b className="text-right text-emerald-300">{perf.simMs.toFixed(2)} ms</b>
              <span>WebGL Render:</span><b className="text-right text-amber-300">{perf.renderMs.toFixed(2)} ms</b>
              {perf.gpuMs !== null && <><span>GPU Timer:</span><b className="text-right text-cyan-300">{perf.gpuMs.toFixed(2)} ms</b></>}
              <span>Stutters &gt;33/50ms:</span><b className={`text-right ${perf.stutters50 > 0 ? "text-rose-400" : "text-emerald-300"}`}>{perf.stutters33} / {perf.stutters50}</b>
              <span>Draw Calls:</span><b className="text-right text-stone-100">{perf.drawCalls}</b>
              <span>Active Tris:</span><b className="text-right text-stone-100">{(perf.triangles / 1000).toFixed(1)}k</b>
              <span>Meshes (Culled):</span><b className="text-right text-stone-100">{perf.meshesDrawn} ({perf.meshesCulled})</b>
              <span>Textures / Res:</span><b className="text-right text-stone-100">{perf.texturesMb.toFixed(0)}MB · {perf.resolution}</b>
            </div>
          </div>
        )}
      </div>

      {/* Center notices / toasts */}
      <div className="absolute bottom-28 left-1/2 flex w-[min(640px,90%)] -translate-x-1/2 flex-col items-center gap-1.5">
        {arsenal.notice && (
          <div className="eow-toast border border-cyan-400/80 bg-stone-950/85 px-4 py-1 text-center text-xs font-bold uppercase tracking-[0.2em] text-cyan-200">
            {arsenal.notice}
          </div>
        )}
        {toasts.map((t) => (
          <div key={t.id} className={`eow-toast border px-4 py-1.5 text-center text-sm font-bold ${t.tone === "secret" ? "border-amber-400 bg-amber-500/20 text-amber-200" : t.tone === "warn" ? "border-rose-500/70 bg-rose-950/60 text-rose-200" : "border-stone-600 bg-stone-950/70 text-stone-100"}`}>{t.text}</div>
        ))}
      </div>

      {/* Bottom-left health */}
      <div className="absolute bottom-5 left-5 flex items-end gap-3">
        <div className={`eow-display eow-shadow text-7xl leading-none ${low ? "text-rose-500" : "text-stone-100"}`}>{s.health}</div>
        <div className="pb-1.5">
          <div className="text-[11px] font-bold uppercase tracking-[0.3em] text-stone-400">SiC Chassis</div>
          <div className="mt-1 h-2 w-40 border border-stone-600 bg-black/60"><div className={`h-full ${low ? "bg-rose-500" : s.health > 100 ? "bg-amber-400" : "bg-emerald-500"}`} style={{ width: `${Math.min(100, (s.health / s.maxHealth) * 100)}%` }} /></div>
        </div>
      </div>

      {/* Bottom-center compact 10-weapon selector strip (1–0) */}
      <div className="absolute bottom-4 left-1/2 hidden -translate-x-1/2 gap-1 md:flex">
        {ARSENAL.map((w, idx) => {
          const active = idx === arsenal.slotIndex;
          const owned = arsenal.unlocked.has(w.id);
          return (
            <div key={w.slot} className={`border px-2 py-1 text-center transition-colors ${active ? "border-amber-400 bg-amber-500/25 text-amber-200" : owned ? "border-stone-700/80 bg-stone-950/70 text-stone-400" : "border-stone-800/50 bg-stone-950/35 text-stone-700"}`}>
              <div className="eow-display text-sm leading-none">{w.slot}</div>
            </div>
          );
        })}
      </div>

      {/* Bottom-right weapon ammo & bespoke telemetry */}
      <div className="absolute bottom-5 right-5 flex flex-col items-end text-right">
        <div className="text-[11px] font-bold uppercase tracking-[0.3em] text-amber-400/90">{slotNum} · {s.weapon}</div>

        {/* Dedicated Daisy Powerline 880-HV pressure gauge & 5.0 s lead pellet loader */}
        {isPowerline ? (
          <div className="mt-1 w-72 border border-amber-500/50 bg-stone-950/85 p-2.5 text-left">
            <div className="flex items-baseline justify-between">
              <span className="text-[10px] font-bold uppercase tracking-[0.2em] text-stone-400">Pneumatic Pressure</span>
              <span className={`eow-display text-xl ${pl.pumps >= 8 ? "text-rose-400" : pl.pumps >= 3 ? "text-emerald-400" : "text-stone-500"}`}>
                {pl.pumps >= 3 ? `${pl.damagePercent}% DMG` : "INERT"} ({pl.pumps}/10)
              </span>
            </div>
            <div className="mt-1.5 grid grid-cols-10 gap-1">
              {Array.from({ length: 10 }, (_, i) => {
                const filled = i < pl.pumps;
                const color = i >= 7 ? "bg-rose-500" : i >= 2 ? "bg-emerald-400" : "bg-stone-400";
                return <div key={i} className={`h-3 border border-stone-700 ${filled ? color : "bg-stone-900"}`} />;
              })}
            </div>
            <div className="mt-2 flex items-center justify-between text-[10px] font-bold uppercase tracking-wider">
              <span className={pl.pelletLoaded ? "text-emerald-400" : pl.loading ? "text-amber-300" : "text-rose-400"}>
                {pl.loading ? `SEATING PELLET ${pl.loadRemaining.toFixed(1)}s` : pl.pelletLoaded ? "BREECH: .22 LEAD LOADED" : "BREECH: EMPTY"}
              </span>
              <span className="text-stone-400">Pellets: <b className="text-stone-100">{pl.pelletsReserve}</b></span>
            </div>
            {pl.loading && (
              <div className="mt-1 h-1.5 w-full bg-stone-800">
                <div className="h-full bg-amber-400 transition-all" style={{ width: `${pl.loadProgress * 100}%` }} />
              </div>
            )}
            <div className="mt-1.5 text-[10px] font-bold uppercase tracking-wider text-amber-200/90">{pl.hint}</div>
          </div>
        ) : (
          <>
            {/* Weapon-specific auxiliary gauges for slots 5, 6, 7, 8, 9, 0 */}
            {s.weaponId === "la-veta-lamp" && (
              <div className="mt-1 flex items-center gap-2 text-[10px] font-bold uppercase tracking-widest">
                <span className={arsenal.lampOverheated ? "text-rose-400" : "text-cyan-300"}>{arsenal.lampOverheated ? "VENTING" : "ARC HEAT"}</span>
                <div className="h-1.5 w-28 bg-stone-800"><div className={`h-full ${arsenal.lampOverheated ? "bg-rose-500" : "bg-cyan-400"}`} style={{ width: `${arsenal.lampHeat * 100}%` }} /></div>
              </div>
            )}
            {s.weaponId === "spanish-peaks-twins" && (
              <div className="mt-1 flex items-center gap-2 text-[10px] font-bold uppercase tracking-widest text-amber-300">
                <span>DRIFT HEAT</span>
                <div className="h-1.5 w-28 bg-stone-800"><div className="h-full bg-orange-500" style={{ width: `${arsenal.twinsHeat * 100}%` }} /></div>
              </div>
            )}
            {s.weaponId === "raton-thumper" && arsenal.thumperActive > 0 && (
              <div className="mt-1 text-[10px] font-bold uppercase tracking-widest text-amber-300">
                {arsenal.thumperActive} LIVE CHARGE{arsenal.thumperActive > 1 ? "S" : ""} · [RMB] REMOTE DETONATE
              </div>
            )}
            {s.weaponId === "ring-auger" && (
              <div className="mt-1 text-[10px] font-bold uppercase tracking-widest text-amber-300">
                {arsenal.ringsInFlight > 0 ? `${arsenal.ringsInFlight} RING OUT — CATCH TO REFUND` : "RICOCHET BOOMERANG RINGS"}
              </div>
            )}
            {s.weaponId === "kuiper-lance" && (
              <div className="mt-1 text-[10px] font-bold uppercase tracking-widest text-cyan-300">
                FREEZE TARGETS → SHATTER ×2.5
              </div>
            )}
            {s.weaponId === "vector-state-ray" && (
              <div className="mt-1 text-[10px] font-bold uppercase tracking-widest text-purple-300">
                {arsenal.vectorActive ? "SPACETIME COLLAPSE ACTIVE" : "GRAVITY SINGULARITY · LIMITED CHARGES"}
              </div>
            )}

            <div className="eow-display eow-shadow text-7xl leading-none text-stone-100">
              {s.reload !== null ? "—" : s.magazine}
              <span className="text-3xl text-amber-400"> / {Number.isFinite(s.reserve) ? s.reserve : "∞"}</span>
            </div>
            {s.magazineSize <= 12 && (
              <div className="mt-1 flex justify-end gap-1">
                {Array.from({ length: s.magazineSize }, (_, i) => (
                  <span key={i} className={`h-3 w-1.5 ${s.reload !== null ? (i < Math.floor(s.reload * s.magazineSize) ? "bg-amber-600" : "bg-stone-700") : i < s.magazine ? (s.weaponId === "vector-state-ray" ? "bg-purple-400" : "bg-amber-300") : "bg-stone-700"}`} />
                ))}
              </div>
            )}
            {s.reload !== null && <div className="mt-1 text-[11px] font-bold uppercase tracking-[0.3em] text-amber-300">Reloading</div>}
          </>
        )}
      </div>
    </>
  );
}
