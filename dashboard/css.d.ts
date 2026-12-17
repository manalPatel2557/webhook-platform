// Side-effect CSS imports (app/layout.tsx); TypeScript 6+ checks them, and next-env.d.ts
// exists only after `next build`, so `npm run typecheck` in CI needs this.
declare module "*.css";
