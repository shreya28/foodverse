"use client";

import { AnimatePresence, motion, useReducedMotion } from "framer-motion";
import { useEffect, useId, useState } from "react";

export const EXPRESSIONS = ["idle", "happy", "thinking", "listening", "talking", "celebrating", "confused", "working", "eating", "sleeping"] as const;
export type Expression = (typeof EXPRESSIONS)[number];

const INK = "#4a2c2a";

/** Blink every few seconds while the eyes are open. */
function useBlink(enabled: boolean) {
  const [closed, setClosed] = useState(false);
  useEffect(() => {
    if (!enabled) return;
    let t: ReturnType<typeof setTimeout>;
    const loop = () => {
      t = setTimeout(() => {
        setClosed(true);
        setTimeout(() => setClosed(false), 140);
        loop();
      }, 2600 + Math.random() * 2400);
    };
    loop();
    return () => clearTimeout(t);
  }, [enabled]);
  return closed;
}

function Eyes({ expression, blink }: { expression: Expression; blink: boolean }) {
  const happyArc = (x: number) => <path d={`M${x - 6} 66 Q${x} 58 ${x + 6} 66`} stroke={INK} strokeWidth="3.2" fill="none" strokeLinecap="round" />;
  const closedLine = (x: number) => <path d={`M${x - 6} 65 Q${x} 69 ${x + 6} 65`} stroke={INK} strokeWidth="3" fill="none" strokeLinecap="round" />;
  const open = (x: number, dx = 0, dy = 0, r = 6) => (
    <g>
      <ellipse cx={x} cy={64} rx={r} ry={r * 1.12} fill={INK} />
      <circle cx={x + 2 + dx} cy={61 + dy} r={2.2} fill="#fff" />
      <circle cx={x - 2 + dx} cy={67 + dy} r={1} fill="#fff" opacity={0.8} />
    </g>
  );
  switch (expression) {
    case "happy":
    case "celebrating":
      return <g>{happyArc(46)}{happyArc(74)}</g>;
    case "sleeping":
    case "eating":
      return <g>{closedLine(46)}{closedLine(74)}</g>;
    case "confused":
      return (
        <g>
          {open(46, 0, 0, 5.5)}
          <path d="M68 64 L80 64" stroke={INK} strokeWidth="3.2" strokeLinecap="round" />
        </g>
      );
    case "thinking":
      return <g>{blink ? <>{closedLine(46)}{closedLine(74)}</> : <>{open(46, 1.5, -2)}{open(74, 1.5, -2)}</>}</g>;
    case "listening":
      return <g>{blink ? <>{closedLine(46)}{closedLine(74)}</> : <>{open(46, 0, 0, 6.6)}{open(74, 0, 0, 6.6)}</>}</g>;
    default:
      return <g>{blink ? <>{closedLine(46)}{closedLine(74)}</> : <>{open(46)}{open(74)}</>}</g>;
  }
}

function Mouth({ expression, still }: { expression: Expression; still: boolean }) {
  switch (expression) {
    case "happy":
      return <path d="M52 76 Q60 88 68 76 Z" fill="#c2414b" stroke={INK} strokeWidth="2.4" strokeLinejoin="round" />;
    case "celebrating":
      return <ellipse cx="60" cy="80" rx="7" ry="6.5" fill="#c2414b" stroke={INK} strokeWidth="2.4" />;
    case "talking":
      return (
        <motion.ellipse cx="60" cy="79" rx="5.5" fill="#c2414b" stroke={INK} strokeWidth="2.4"
          initial={{ ry: 2 }} animate={still ? { ry: 3.5 } : { ry: [2, 5, 2.5, 4.5, 2] }}
          transition={{ duration: 0.7, repeat: Infinity, ease: "easeInOut" }} />
      );
    case "thinking":
      return <circle cx="63" cy="79" r="2.6" fill="none" stroke={INK} strokeWidth="2.4" />;
    case "confused":
      return <path d="M52 80 Q56 76 60 80 Q64 84 68 80" fill="none" stroke={INK} strokeWidth="2.6" strokeLinecap="round" />;
    case "working":
      return <path d="M54 79 L66 79" stroke={INK} strokeWidth="2.6" strokeLinecap="round" />;
    case "eating":
      return (
        <motion.path fill="none" stroke={INK} strokeWidth="2.6" strokeLinecap="round"
          initial={{ d: "M54 78 Q60 82 66 78" }}
          animate={still ? undefined : { d: ["M54 78 Q60 82 66 78", "M54 80 Q60 76 66 80", "M54 78 Q60 82 66 78"] }}
          transition={{ duration: 0.5, repeat: Infinity }} />
      );
    case "sleeping":
      return <ellipse cx="60" cy="79" rx="3" ry="2.2" fill="#c2414b" opacity="0.8" />;
    default:
      return <path d="M54 77 Q60 83 66 77" fill="none" stroke={INK} strokeWidth="2.6" strokeLinecap="round" />;
  }
}

function Extras({ expression, still }: { expression: Expression; still: boolean }) {
  const float = still ? {} : { animate: { y: [0, -4, 0], opacity: [0.6, 1, 0.6] }, transition: { duration: 2, repeat: Infinity } };
  switch (expression) {
    case "working":
      return (
        <g stroke={INK} strokeWidth="2.4" fill="rgba(255,255,255,0.35)">
          <circle cx="46" cy="64" r="10" />
          <circle cx="74" cy="64" r="10" />
          <path d="M56 63 Q60 60 64 63" fill="none" />
        </g>
      );
    case "thinking":
      return (
        <motion.g fill="#b9a7f5" {...float}>
          <circle cx="94" cy="34" r="3" />
          <circle cx="102" cy="24" r="4.5" />
          <circle cx="112" cy="12" r="6" />
        </motion.g>
      );
    case "confused":
      return (
        <motion.text x="96" y="34" fontSize="20" fontWeight="800" fill="#b9a7f5" fontFamily="sans-serif" {...float}>?</motion.text>
      );
    case "sleeping":
      return (
        <motion.g fill="#9a8ad8" fontFamily="sans-serif" fontWeight="800" {...float}>
          <text x="92" y="36" fontSize="12">z</text>
          <text x="102" y="24" fontSize="16">Z</text>
        </motion.g>
      );
    case "celebrating":
      return (
        <motion.g animate={still ? undefined : { rotate: [0, 12, -8, 0] }} transition={{ duration: 1.2, repeat: Infinity }} style={{ originX: "60px", originY: "60px" }}>
          <rect x="14" y="20" width="6" height="6" rx="1.5" fill="#ffd45e" transform="rotate(20 17 23)" />
          <rect x="100" y="28" width="6" height="6" rx="1.5" fill="#7ed6a7" transform="rotate(-15 103 31)" />
          <circle cx="24" cy="44" r="3" fill="#ff8fa3" />
          <circle cx="104" cy="50" r="3" fill="#b9a7f5" />
          <path d="M92 14 l2 5 5 1 -4 3 1 5 -4 -3 -4 3 1 -5 -4 -3 5 -1z" fill="#ffd45e" />
        </motion.g>
      );
    case "eating":
      return (
        <g>
          <circle cx="86" cy="90" r="11" fill="#e9b26b" stroke={INK} strokeWidth="2" />
          <circle cx="82" cy="87" r="1.8" fill={INK} />
          <circle cx="89" cy="93" r="1.8" fill={INK} />
          <circle cx="88" cy="85" r="1.4" fill={INK} />
          <path d="M93 82 a5 5 0 0 1 4 6" fill="#fff8ef" stroke="none" />
        </g>
      );
    case "listening":
      return <motion.path d="M100 56 q6 8 0 16 M106 52 q9 12 0 24" stroke="#ff8fa3" strokeWidth="2.4" fill="none" strokeLinecap="round" {...float} />;
    default:
      return null;
  }
}

/** Munchi, a round strawberry-bun with a leafy sprout. Purely decorative: give it a label where it means something. */
export function MunchiMascot({ expression = "idle", size = 64, className, title }: { expression?: Expression; size?: number; className?: string; title?: string }) {
  const reduce = useReducedMotion() ?? false;
  const blink = useBlink(!reduce && !["happy", "celebrating", "sleeping", "eating"].includes(expression));
  const gid = useId().replace(/:/g, "");

  const body = reduce
    ? {}
    : expression === "celebrating"
      ? { animate: { y: [0, -8, 0], scale: [1, 1.04, 1] }, transition: { duration: 0.7, repeat: Infinity, ease: "easeOut" as const } }
      : expression === "sleeping"
        ? { animate: { scaleY: [1, 1.03, 1] }, transition: { duration: 3.2, repeat: Infinity, ease: "easeInOut" as const } }
        : expression === "listening"
          ? { animate: { rotate: -6 }, transition: { type: "spring" as const, stiffness: 160, damping: 12 } }
          : { animate: { y: [0, -2.5, 0], rotate: 0 }, transition: { duration: 2.8, repeat: Infinity, ease: "easeInOut" as const } };

  return (
    <svg viewBox="0 0 120 120" width={size} height={size} className={className} role={title ? "img" : undefined} aria-hidden={title ? undefined : true} aria-label={title}>
      <defs>
        <radialGradient id={`b${gid}`} cx="40%" cy="35%" r="75%">
          <stop offset="0%" stopColor="#ffe3cf" />
          <stop offset="60%" stopColor="#ffb68f" />
          <stop offset="100%" stopColor="#ff8f6b" />
        </radialGradient>
      </defs>
      <ellipse cx="60" cy="112" rx="30" ry="4" fill="#4a2c2a" opacity="0.1" />
      <motion.g {...body} style={{ originX: "60px", originY: "100px" }}>
        {/* arms */}
        <ellipse cx="20" cy="80" rx="7" ry="9" fill="#ffa07e" stroke={INK} strokeWidth="2" transform={expression === "celebrating" ? "rotate(-40 20 80) translate(-2 -10)" : "rotate(-20 20 80)"} />
        <ellipse cx="100" cy="80" rx="7" ry="9" fill="#ffa07e" stroke={INK} strokeWidth="2" transform={expression === "celebrating" ? "rotate(40 100 80) translate(2 -10)" : "rotate(20 100 80)"} />
        {/* body */}
        <path d="M60 28 C88 28 104 48 104 72 C104 96 86 108 60 108 C34 108 16 96 16 72 C16 48 32 28 60 28 Z" fill={`url(#b${gid})`} stroke={INK} strokeWidth="2.6" />
        {/* seeds */}
        <g fill="#ffe9a8" opacity="0.9">
          <ellipse cx="34" cy="50" rx="1.6" ry="2.4" transform="rotate(-20 34 50)" />
          <ellipse cx="86" cy="50" rx="1.6" ry="2.4" transform="rotate(20 86 50)" />
          <ellipse cx="28" cy="92" rx="1.6" ry="2.4" />
          <ellipse cx="92" cy="92" rx="1.6" ry="2.4" />
          <ellipse cx="60" cy="100" rx="1.6" ry="2.4" />
        </g>
        {/* leafy sprout */}
        <g stroke={INK} strokeWidth="2.2" strokeLinejoin="round">
          <path d="M60 30 C52 18 40 18 36 24 C44 26 52 28 60 30 Z" fill="#7ed6a7" />
          <path d="M60 30 C68 18 80 18 84 24 C76 26 68 28 60 30 Z" fill="#7ed6a7" />
          <path d="M60 30 C58 20 60 12 66 8" fill="none" />
        </g>
        {/* blush */}
        <ellipse cx="34" cy="76" rx="7" ry="4.5" fill="#ff8fa3" opacity={expression === "eating" ? 0.85 : 0.55} />
        <ellipse cx="86" cy="76" rx="7" ry="4.5" fill="#ff8fa3" opacity={expression === "eating" ? 0.85 : 0.55} />
        <Eyes expression={expression} blink={blink} />
        <Mouth expression={expression} still={reduce} />
      </motion.g>
      <AnimatePresence>
        <motion.g key={expression} initial={{ opacity: 0, scale: 0.8 }} animate={{ opacity: 1, scale: 1 }} exit={{ opacity: 0 }} transition={{ duration: 0.2 }}>
          <Extras expression={expression} still={reduce} />
        </motion.g>
      </AnimatePresence>
    </svg>
  );
}
