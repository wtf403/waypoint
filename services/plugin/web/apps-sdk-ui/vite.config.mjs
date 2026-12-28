import {defineConfig} from "vite";
import tailwindcss from "@tailwindcss/vite";
// The constrained app artifact never contains the parked account-provider tools.
// A separate explicit web-review bundle keeps those source contracts for local
// fictional verification; independent access constants still default off.
// Only the single-inline constrained build omits Vite's unused module-preload
// polyfill; the inliner rejects extra chunks or dynamic imports.
export default defineConfig(({mode})=>({define:{"import.meta.env.WAYPOINT_OPTIONAL_UI":JSON.stringify(mode === "web-review" ? "review" : "off")},plugins:[tailwindcss()],build:{modulePreload:{polyfill:mode === "web-review"},cssCodeSplit:false,assetsInlineLimit:100000000,rollupOptions:{output:{inlineDynamicImports:true}}}}));
