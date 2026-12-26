import {defineConfig} from "vite";
import tailwindcss from "@tailwindcss/vite";
export default defineConfig({plugins:[tailwindcss()],build:{cssCodeSplit:false,assetsInlineLimit:100000000,rollupOptions:{output:{inlineDynamicImports:true}}}});
