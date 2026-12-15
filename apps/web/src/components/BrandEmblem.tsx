import React from 'react';

interface BrandEmblemProps {
  className?: string;
  /** Accessible label when rendered as a standalone image; omit for decorative use. */
  title?: string;
}

/**
 * SentinelX-AI custom emblem: a shield with radar sweep rings and neural nodes.
 * Colours come from semantic CSS tokens so it adapts to dark and light themes.
 */
export default function BrandEmblem({ className = 'w-8 h-8', title }: BrandEmblemProps) {
  const gradientId = React.useId();
  return (
    <svg
      viewBox="0 0 64 64"
      className={className}
      role={title ? 'img' : undefined}
      aria-label={title}
      aria-hidden={title ? undefined : true}
      focusable="false"
    >
      <defs>
        <linearGradient id={`${gradientId}-shield`} x1="8" y1="4" x2="56" y2="60" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="rgb(var(--accent-soft))" />
          <stop offset="55%" stopColor="rgb(var(--accent))" />
          <stop offset="100%" stopColor="rgb(var(--purple))" />
        </linearGradient>
        <linearGradient id={`${gradientId}-metal`} x1="12" y1="8" x2="52" y2="58" gradientUnits="userSpaceOnUse">
          <stop offset="0%" stopColor="rgb(var(--surface))" stopOpacity="0.95" />
          <stop offset="100%" stopColor="rgb(var(--canvas))" stopOpacity="0.98" />
        </linearGradient>
      </defs>
      {/* Metallic shield silhouette */}
      <path
        d="M32 4.5 54 12v17.5c0 13.4-8.8 24.1-22 30-13.2-5.9-22-16.6-22-30V12L32 4.5Z"
        fill={`url(#${gradientId}-metal)`}
        stroke={`url(#${gradientId}-shield)`}
        strokeWidth="3"
        strokeLinejoin="round"
      />
      {/* Radar rings */}
      <circle cx="32" cy="30" r="14" fill="none" stroke="rgb(var(--accent))" strokeOpacity="0.35" strokeWidth="1.4" />
      <circle cx="32" cy="30" r="9" fill="none" stroke="rgb(var(--accent))" strokeOpacity="0.55" strokeWidth="1.4" />
      {/* Radar sweep wedge */}
      <path d="M32 30 43.5 21.5A14 14 0 0 0 32 16Z" fill="rgb(var(--accent))" fillOpacity="0.22" />
      {/* Neural network links */}
      <g stroke="rgb(var(--accent-soft))" strokeWidth="1.3" strokeOpacity="0.9">
        <line x1="21" y1="24" x2="32" y2="19" />
        <line x1="32" y1="19" x2="43" y2="25" />
        <line x1="21" y1="24" x2="26" y2="36" />
        <line x1="26" y1="36" x2="39" y2="38" />
        <line x1="43" y1="25" x2="39" y2="38" />
        <line x1="32" y1="19" x2="32" y2="30" />
      </g>
      {/* Neural nodes */}
      <g fill="rgb(var(--accent))">
        <circle cx="21" cy="24" r="2.2" />
        <circle cx="32" cy="19" r="2.4" />
        <circle cx="43" cy="25" r="2.2" />
        <circle cx="26" cy="36" r="2" />
        <circle cx="39" cy="38" r="2" />
        <circle cx="32" cy="30" r="2.8" fill="rgb(var(--purple))" />
      </g>
      {/* Shield base accent */}
      <path
        d="M24 50.5c2.6 1.6 5.3 2.7 8 3.6 2.7-.9 5.4-2 8-3.6"
        fill="none"
        stroke="rgb(var(--accent))"
        strokeOpacity="0.5"
        strokeWidth="1.5"
        strokeLinecap="round"
      />
    </svg>
  );
}
