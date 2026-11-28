import { cn } from "@/lib/utils";

/*
  The person as the recogniser sees them: pose keypoints plus 21 points per hand (MediaPipe layout).
  Hands carry the signal color because they carry the message. Purely decorative: aria-hidden.
*/

type Pt = readonly [number, number];

const FACE: Pt[] = [
  [160, 92], [150, 80], [144, 80], [138, 80], [170, 80], [176, 80], [182, 80], [128, 86], [192, 86], [152, 108], [168, 108],
];
const SHOULDER_L: Pt = [106, 170];
const SHOULDER_R: Pt = [214, 170];
const ELBOW_L: Pt = [86, 268];
const ELBOW_R: Pt = [234, 268];
const HIP_L: Pt = [126, 356];
const HIP_R: Pt = [194, 356];

/** Five fingers of four joints each, fanned from the wrist along `angle` (degrees, 0 = right, -90 = up). */
function hand(wrist: Pt, angle: number, mirror: boolean): Pt[] {
  const rad = (d: number) => (d * Math.PI) / 180;
  const fingers = [
    { offset: mirror ? 50 : -50, lengths: [14, 12, 11, 9] },
    { offset: mirror ? 20 : -20, lengths: [22, 14, 11, 9] },
    { offset: mirror ? 6 : -6, lengths: [24, 15, 12, 10] },
    { offset: mirror ? -8 : 8, lengths: [22, 14, 11, 9] },
    { offset: mirror ? -22 : 22, lengths: [19, 11, 9, 7] },
  ];
  const points: Pt[] = [wrist];
  for (const finger of fingers) {
    let [x, y] = wrist;
    const a = rad(angle + finger.offset);
    for (const len of finger.lengths) {
      x += Math.cos(a) * len;
      y += Math.sin(a) * len;
      points.push([Math.round(x * 10) / 10, Math.round(y * 10) / 10]);
    }
  }
  return points;
}

const HAND_L = hand([136, 244], -76, false);
const HAND_R = hand([186, 250], -106, true);

const BONES = (pts: Pt[]) => [0, 4, 8, 12, 16].flatMap((base) => [0, 1, 2, 3].map((i) => [i === 0 ? pts[0] : pts[base + i], pts[base + i + 1]] as const));

function Dots({ points, r, className, delayStep = 0.07 }: { points: Pt[]; r: number; className: string; delayStep?: number }) {
  return points.map(([x, y], i) => (
    <circle key={i} cx={x} cy={y} r={r} className={cn("signer-dot", className)} style={{ animationDelay: `${(i * delayStep).toFixed(2)}s` }} />
  ));
}

function Line({ a, b }: { a: Pt; b: Pt }) {
  return <line x1={a[0]} y1={a[1]} x2={b[0]} y2={b[1]} />;
}

function Forearm({ elbow, points, className }: { elbow: Pt; points: Pt[]; className: string }) {
  return (
    <g className={className} style={{ transformOrigin: `${elbow[0]}px ${elbow[1]}px` }}>
      <g className="stroke-current opacity-20" strokeWidth={1.25}>
        {BONES(points).map(([a, b], i) => (
          <Line key={i} a={a} b={b} />
        ))}
      </g>
      <line x1={elbow[0]} y1={elbow[1]} x2={points[0][0]} y2={points[0][1]} className="stroke-current opacity-45" strokeWidth={2.5} strokeLinecap="round" />
      <Dots points={points.slice(1)} r={3.2} className="fill-signal" delayStep={0.04} />
      {/* The wrist joint in ink: where the arm hands over to the hand, so the two read as one limb. */}
      <circle cx={points[0][0]} cy={points[0][1]} r={4.6} className="fill-current" />
    </g>
  );
}

export function SignerDots({ className, still = false }: { className?: string; still?: boolean }) {
  return (
    <svg viewBox="0 0 320 380" aria-hidden focusable="false" className={cn("text-ink", still && "[&_*]:!animate-none", className)}>
      <g className="stroke-current opacity-30" strokeWidth={2} fill="none">
        <circle cx={160} cy={92} r={44} strokeDasharray="2 5" strokeLinecap="round" />
        <Line a={[160, 136]} b={[160, 170]} />
        <Line a={SHOULDER_L} b={SHOULDER_R} />
        <Line a={SHOULDER_L} b={ELBOW_L} />
        <Line a={SHOULDER_R} b={ELBOW_R} />
        <Line a={SHOULDER_L} b={HIP_L} />
        <Line a={SHOULDER_R} b={HIP_R} />
        <Line a={HIP_L} b={HIP_R} />
      </g>
      <Dots points={[...FACE, SHOULDER_L, SHOULDER_R, ELBOW_L, ELBOW_R, HIP_L, HIP_R]} r={3.4} className="fill-current" />
      <Forearm elbow={ELBOW_L} points={HAND_L} className="signer-forearm-left" />
      <Forearm elbow={ELBOW_R} points={HAND_R} className="signer-forearm-right" />
    </svg>
  );
}
