import React from "react";
import { cn } from "@/lib/utils";

export const Button = React.forwardRef<
  HTMLButtonElement,
  React.ButtonHTMLAttributes<HTMLButtonElement> & {
    variant?: "primary" | "secondary" | "ghost" | "danger" | "warm";
    size?: "sm" | "md" | "lg" | "icon";
  }
>(({ className, variant = "secondary", size = "md", ...props }, ref) => {
  const variants = {
    primary: "bg-accent text-accent-fg hover:brightness-105 active:scale-[0.98] shadow-card",
    warm: "bg-autumn text-white hover:brightness-105 active:scale-[0.98] shadow-card",
    secondary: "bg-card text-ink border border-border hover:bg-surface hover:border-ink-subtle/35 active:scale-[0.985]",
    ghost: "bg-transparent text-ink-muted hover:text-ink hover:bg-surface active:scale-[0.985]",
    danger: "bg-danger-soft text-danger border border-danger/25 hover:bg-danger hover:text-white active:scale-[0.98]",
  };
  const sizes = {
    sm: "h-8 px-3 text-xs rounded-lg gap-1.5",
    md: "h-9 px-3.5 text-sm rounded-xl gap-2",
    lg: "h-11 px-5 text-sm rounded-xl gap-2",
    icon: "h-8 w-8 rounded-lg justify-center",
  };
  return (
    <button
      ref={ref}
      className={cn(
        "inline-flex items-center font-medium transition-all duration-150 disabled:opacity-45 disabled:cursor-not-allowed select-none",
        variants[variant],
        sizes[size],
        className
      )}
      {...props}
    />
  );
});
Button.displayName = "Button";

export function Card({
  className,
  children,
  ...props
}: React.HTMLAttributes<HTMLDivElement>) {
  return (
    <div
      className={cn(
        "bg-card border border-border rounded-2xl shadow-card transition-colors",
        className
      )}
      {...props}
    >
      {children}
    </div>
  );
}

export function Badge({
  className,
  tone = "neutral",
  children,
}: {
  className?: string;
  tone?: "neutral" | "accent" | "warm" | "danger";
  children: React.ReactNode;
}) {
  const tones = {
    neutral: "bg-surface text-ink-muted border-border",
    accent: "bg-accent-soft text-accent border-accent/20",
    warm: "bg-warm-soft text-warm border-warm/20",
    danger: "bg-danger-soft text-danger border-danger/20",
  };
  return (
    <span
      className={cn(
        "inline-flex items-center gap-1 px-2 py-0.5 text-[11px] font-medium rounded-full border",
        tones[tone],
        className
      )}
    >
      {children}
    </span>
  );
}

export const Input = React.forwardRef<
  HTMLInputElement,
  React.InputHTMLAttributes<HTMLInputElement>
>(({ className, ...props }, ref) => (
  <input
    ref={ref}
    className={cn(
      "w-full h-9 px-3 rounded-xl bg-canvas border border-border text-sm text-ink placeholder:text-ink-subtle focus:outline-none focus:border-accent transition-colors",
      className
    )}
    {...props}
  />
));
Input.displayName = "Input";

export const Textarea = React.forwardRef<
  HTMLTextAreaElement,
  React.TextareaHTMLAttributes<HTMLTextAreaElement>
>(({ className, ...props }, ref) => (
  <textarea
    ref={ref}
    className={cn(
      "w-full px-3.5 py-2.5 rounded-xl bg-canvas border border-border text-sm text-ink placeholder:text-ink-subtle focus:outline-none focus:border-accent transition-colors resize-y",
      className
    )}
    {...props}
  />
));
Textarea.displayName = "Textarea";

export function Select({
  className,
  children,
  ...props
}: React.SelectHTMLAttributes<HTMLSelectElement>) {
  return (
    <select
      className={cn(
        "h-9 px-3 rounded-xl bg-canvas border border-border text-sm text-ink focus:outline-none focus:border-accent transition-colors",
        className
      )}
      {...props}
    >
      {children}
    </select>
  );
}

export function EmptyState({
  icon,
  title,
  description,
  action,
}: {
  icon: React.ReactNode;
  title: string;
  description: string;
  action?: React.ReactNode;
}) {
  return (
    <div className="flex flex-col items-center justify-center text-center py-14 px-6 border border-dashed border-border rounded-2xl bg-card/50">
      <div className="w-11 h-11 rounded-2xl bg-surface flex items-center justify-center text-ink-muted mb-3.5">
        {icon}
      </div>
      <h3 className="text-sm font-semibold text-ink mb-1.5">{title}</h3>
      <p className="text-xs text-ink-muted max-w-sm leading-relaxed mb-4">{description}</p>
      {action}
    </div>
  );
}

export function Switch({
  checked,
  onChange,
  label,
}: {
  checked: boolean;
  onChange: (next: boolean) => void;
  label?: string;
}) {
  return (
    <button
      type="button"
      role="switch"
      aria-checked={checked}
      onClick={() => onChange(!checked)}
      className="inline-flex items-center gap-2.5 text-sm text-ink select-none"
    >
      <span
        className={cn(
          "relative inline-flex h-5 w-9 items-center rounded-full transition-colors",
          checked ? "bg-accent" : "bg-border"
        )}
      >
        <span
          className={cn(
            "inline-block h-3.5 w-3.5 transform rounded-full bg-white shadow transition-transform",
            checked ? "translate-x-4" : "translate-x-1"
          )}
        />
      </span>
      {label && <span>{label}</span>}
    </button>
  );
}
