import {defineConfig} from 'vite';
import {fileURLToPath} from 'node:url';
import tailwindcss from '@tailwindcss/vite';
const app=fileURLToPath(new URL('./src/App.tsx',import.meta.url));
const host=fileURLToPath(new URL('./src/browser-host.ts',import.meta.url));
// The same exact React App, same CSS and SDK two dependencies. Only its
// host transport differs. Never install this alias in the MCP build config.
export default defineConfig({define:{'import.meta.env.WAYPOINT_OPTIONAL_UI':JSON.stringify('off')},plugins:[{name:'waypoint-owner-browser-host',enforce:'pre',resolveId(source,importer){if(source==='./host'&&importer===app)return host}},tailwindcss()],
 build:{outDir:'dist-browser',cssCodeSplit:false,assetsInlineLimit:100000000,rollupOptions:{output:{inlineDynamicImports:true}}}});
