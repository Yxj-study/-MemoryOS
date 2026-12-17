import { cn } from "@/lib/utils";

/**
 * 拾忆 · MemoryOS Independent Brand SVG Logo
 * Motif: Open memory time-ring + autumn-gold meridian spark + quiet architectural leaf curve.
 */
export function ShiyiLogo({
  size = 32,
  className,
}: {
  size?: number;
  className?: string;
}) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={cn("shrink-0", className)}
      aria-label="拾忆 MemoryOS Logo"
    >
      <rect width="40" height="40" rx="11" fill="var(--accent)" />
      {/* Subtle outer memory orbit */}
      <circle
        cx="20"
        cy="20"
        r="13.2"
        stroke="rgba(250, 248, 244, 0.28)"
        strokeWidth="1.2"
        strokeDasharray="2.5 3.5"
      />
      {/* Open time arc */}
      <path
        d="M29.4 16.5A10.2 10.2 0 1 1 24.5 10.8"
        stroke="#FAF8F4"
        strokeWidth="2.1"
        strokeLinecap="round"
      />
      {/* Stylized memory leaf / time petal inside */}
      <path
        d="M15.6 25.2C16.2 19.6 20.1 15.6 26.2 14.5C25.3 20.3 21.6 24.4 15.6 25.2Z"
        fill="rgba(250, 248, 244, 0.94)"
      />
      {/* Central vein */}
      <path
        d="M14.2 26.6L22.4 18.4"
        stroke="var(--accent)"
        strokeWidth="1.4"
        strokeLinecap="round"
      />
      {/* Autumn-leaf gold time spark */}
      <circle cx="28.3" cy="12.2" r="2.3" fill="#DFAC62" />
    </svg>
  );
}

export type AvatarStyleKey = "wutong-teal" | "wutong-gold" | "wutong-dawn" | "wutong-night";

export const AVATAR_STYLE_OPTIONS: Array<{ id: AvatarStyleKey; label: string; desc: string }> = [
  { id: "wutong-teal", label: "青岚梧桐", desc: "青绿底色与秋叶金脉" },
  { id: "wutong-gold", label: "秋叶鎏金", desc: "暖金落叶与米白时光环" },
  { id: "wutong-dawn", label: "晨光素纸", desc: "柔和米白与青金叶影" },
  { id: "wutong-night", label: "静夜星环", desc: "深灰蓝夜色与柔金叶脉" },
];

const AVATAR_PALETTES: Record<
  AvatarStyleKey,
  {
    bg: string;
    ring: string;
    tick: string;
    leafFill: string;
    leafHighlight: string;
    vein: string;
    spark: string;
  }
> = {
  "wutong-teal": {
    bg: "#235A57",
    ring: "rgba(250, 248, 244, 0.32)",
    tick: "rgba(223, 172, 98, 0.85)",
    leafFill: "#DFAC62",
    leafHighlight: "#F3D399",
    vein: "#235A57",
    spark: "#FAF8F4",
  },
  "wutong-gold": {
    bg: "#B67D38",
    ring: "rgba(250, 248, 244, 0.36)",
    tick: "#FAF8F4",
    leafFill: "#FAF8F4",
    leafHighlight: "#F3E6CE",
    vein: "#9A6629",
    spark: "#2C6D6A",
  },
  "wutong-dawn": {
    bg: "#EFE9DD",
    ring: "rgba(44, 109, 106, 0.28)",
    tick: "#C48B3F",
    leafFill: "#2C6D6A",
    leafHighlight: "#498C88",
    vein: "#F6F1E7",
    spark: "#C48B3F",
  },
  "wutong-night": {
    bg: "#162126",
    ring: "rgba(91, 169, 163, 0.35)",
    tick: "#DFAC62",
    leafFill: "#5BA9A3",
    leafHighlight: "#DFAC62",
    vein: "#162126",
    spark: "#DFAC62",
  },
};

/**
 * 知秋（小秋）Dedicated Companion SVG Avatar
 * Elements: Five-lobed sycamore (梧桐叶) + concentric memory orbit + subtle time dial ticks.
 */
export function ZhiqiuAvatar({
  size = 48,
  styleKey = "wutong-teal",
  breathing = false,
  className,
}: {
  size?: number;
  styleKey?: string;
  breathing?: boolean;
  className?: string;
}) {
  const pal = AVATAR_PALETTES[(styleKey as AvatarStyleKey) || "wutong-teal"] || AVATAR_PALETTES["wutong-teal"];

  return (
    <div
      className={cn("relative inline-flex items-center justify-center shrink-0 select-none", className)}
      style={{ width: size, height: size }}
    >
      <svg
        width={size}
        height={size}
        viewBox="0 0 80 80"
        fill="none"
        xmlns="http://www.w3.org/2000/svg"
        className={cn(breathing && "animate-zhiqiu-breathe")}
        aria-label="AI 伙伴专属梧桐叶头像"
      >
        {/* Base medallion */}
        <circle cx="40" cy="40" r="38" fill={pal.bg} />

        {/* Concentric memory time ring */}
        <circle cx="40" cy="40" r="33.5" stroke={pal.ring} strokeWidth="1.2" />
        <g className={breathing ? "animate-ring-slow" : undefined}>
          <circle
            cx="40"
            cy="40"
            r="29"
            stroke={pal.ring}
            strokeWidth="1"
            strokeDasharray="2.5 5.5"
          />
          {/* Subtle 4-season time ticks */}
          <line x1="40" y1="6.5" x2="40" y2="10.2" stroke={pal.tick} strokeWidth="1.6" strokeLinecap="round" />
          <line x1="73.5" y1="40" x2="69.8" y2="40" stroke={pal.tick} strokeWidth="1.4" strokeLinecap="round" />
          <line x1="40" y1="73.5" x2="40" y2="69.8" stroke={pal.tick} strokeWidth="1.4" strokeLinecap="round" />
          <line x1="6.5" y1="40" x2="10.2" y2="40" stroke={pal.tick} strokeWidth="1.4" strokeLinecap="round" />
        </g>

        {/* Graceful 5-lobed Sycamore / Wutong Leaf (一叶知秋) */}
        <path
          d="M40 16.5
             C42.2 22.8, 45.6 26.2, 47.2 28.4
             C51.6 26.8, 56.8 25.4, 60.4 27.6
             C58.2 32.8, 55.2 36.2, 52.8 38.4
             C56.2 41.2, 58.6 44.6, 58.8 48.2
             C53.6 48.8, 48.8 47.6, 45.2 46.2
             C44.4 49.4, 42.6 52.0, 40 53.6
             C37.4 52.0, 35.6 49.4, 34.8 46.2
             C31.2 47.6, 26.4 48.8, 21.2 48.2
             C21.4 44.6, 23.8 41.2, 27.2 38.4
             C24.8 36.2, 21.8 32.8, 19.6 27.6
             C23.2 25.4, 28.4 26.8, 32.8 28.4
             C34.4 26.2, 37.8 22.8, 40 16.5Z"
          fill={pal.leafFill}
        />

        {/* Delicate right-half warm light facet */}
        <path
          d="M40 16.5
             C42.2 22.8, 45.6 26.2, 47.2 28.4
             C51.6 26.8, 56.8 25.4, 60.4 27.6
             C58.2 32.8, 55.2 36.2, 52.8 38.4
             C56.2 41.2, 58.6 44.6, 58.8 48.2
             C53.6 48.8, 48.8 47.6, 45.2 46.2
             C44.4 49.4, 42.6 52.0, 40 53.6Z"
          fill={pal.leafHighlight}
          fillOpacity="0.42"
        />

        {/* Leaf veins & curved stem */}
        <path
          d="M40 24.5V53.6C40 58.2 39.2 61.5 36.8 64.5"
          stroke={pal.vein}
          strokeWidth="1.75"
          strokeLinecap="round"
        />
        <path
          d="M40 43.2L53.4 31.8M40 43.2L26.6 31.8M40 47.5L51.5 45.8M40 47.5L28.5 45.8"
          stroke={pal.vein}
          strokeWidth="1.25"
          strokeLinecap="round"
          strokeOpacity="0.78"
        />

        {/* Small memory dew / time spark */}
        <circle cx="57.5" cy="19.5" r="2.1" fill={pal.spark} fillOpacity="0.88" />
      </svg>
    </div>
  );
}

/**
 * Recognizable Official-Style Geometric SVG Marks for AI Model Vendors
 */
export function VendorLogo({
  providerKey,
  size = 28,
  className,
}: {
  providerKey: string;
  size?: number;
  className?: string;
}) {
  const k = providerKey.toLowerCase();

  // Ollama — minimal llama silhouette emblem
  if (k.includes("ollama")) {
    return (
      <svg width={size} height={size} viewBox="0 0 32 32" fill="none" className={cn("shrink-0", className)}>
        <rect width="32" height="32" rx="9" fill="#1F2421" />
        <path
          d="M11.5 8.5C11.5 7.4 12.8 7.1 13.4 8.1L14.8 10.6H17.2L18.6 8.1C19.2 7.1 20.5 7.4 20.5 8.5V12.4C22.2 13.6 23.2 15.5 23.2 17.7C23.2 21.6 20.1 24.4 16 24.4C11.9 24.4 8.8 21.6 8.8 17.7C8.8 15.5 9.8 13.6 11.5 12.4V8.5Z"
          fill="#FAF8F4"
        />
        <circle cx="13.4" cy="17.2" r="1.2" fill="#1F2421" />
        <circle cx="18.6" cy="17.2" r="1.2" fill="#1F2421" />
        <path d="M14.7 20.2C15.4 20.8 16.6 20.8 17.3 20.2" stroke="#1F2421" strokeWidth="1.2" strokeLinecap="round" />
      </svg>
    );
  }

  // Zhipu GLM — crisp Z-prism emblem
  if (k.includes("zhipu") || k.includes("glm")) {
    return (
      <svg width={size} height={size} viewBox="0 0 32 32" fill="none" className={cn("shrink-0", className)}>
        <rect width="32" height="32" rx="9" fill="#2E5AAC" />
        <path
          d="M9.5 10.2H22.5L11.8 21.8H22.5"
          stroke="#FFFFFF"
          strokeWidth="2.4"
          strokeLinecap="round"
          strokeLinejoin="round"
        />
        <circle cx="22.4" cy="10.2" r="1.8" fill="#89B4FA" />
      </svg>
    );
  }

  // DeepSeek — calm deep-blue stylized whale mark
  if (k.includes("deepseek")) {
    return (
      <svg width={size} height={size} viewBox="0 0 32 32" fill="none" className={cn("shrink-0", className)}>
        <rect width="32" height="32" rx="9" fill="#2F59C2" />
        <path
          d="M7.5 18.8C9.8 13.4 14.6 10.6 19.6 11.6C22.4 12.2 24.5 14.2 24.8 17.1C22.9 16.4 21.4 16.8 20.4 18.2C19.2 20.4 16.6 22.1 13.2 22.1C10.5 22.1 8.6 20.8 7.5 18.8Z"
          fill="#FFFFFF"
        />
        <path d="M22.2 10.5L25.4 8.8L24.5 12.2" stroke="#9FC2FF" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        <circle cx="17.8" cy="15.3" r="1.15" fill="#2F59C2" />
      </svg>
    );
  }

  // Qwen / Tongyi — geometric 4-point star knot
  if (k.includes("qwen") || k.includes("tongyi")) {
    return (
      <svg width={size} height={size} viewBox="0 0 32 32" fill="none" className={cn("shrink-0", className)}>
        <rect width="32" height="32" rx="9" fill="#5246B8" />
        <path
          d="M16 7.5L18.8 13.2L24.5 16L18.8 18.8L16 24.5L13.2 18.8L7.5 16L13.2 13.2L16 7.5Z"
          stroke="#FFFFFF"
          strokeWidth="1.9"
          strokeLinejoin="round"
        />
        <circle cx="16" cy="16" r="2.3" fill="#C4B5FD" />
      </svg>
    );
  }

  // OpenAI Compatible — clean hexagonal knot
  if (k.includes("openai")) {
    return (
      <svg width={size} height={size} viewBox="0 0 32 32" fill="none" className={cn("shrink-0", className)}>
        <rect width="32" height="32" rx="9" fill="#1E7B6E" />
        <polygon
          points="16,7.8 23.1,11.9 23.1,20.1 16,24.2 8.9,20.1 8.9,11.9"
          stroke="#FFFFFF"
          strokeWidth="1.8"
          fill="none"
        />
        <circle cx="16" cy="16" r="3.2" stroke="#FFFFFF" strokeWidth="1.6" />
      </svg>
    );
  }

  // Custom vendor — refined autumn-gold prism
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" className={cn("shrink-0", className)}>
      <rect width="32" height="32" rx="9" fill="var(--autumn)" />
      <rect x="9.5" y="9.5" width="13" height="13" rx="3.5" stroke="#FFFFFF" strokeWidth="1.8" />
      <circle cx="16" cy="16" r="2.2" fill="#FFFFFF" />
    </svg>
  );
}
