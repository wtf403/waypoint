const colors=['--color-background-primary','--color-background-secondary','--color-text-primary','--color-text-secondary','--color-border-primary'];
function setTheme(root:HTMLElement,mode:'dark'|'light'){
 if(root.dataset.theme!==mode)for(const key of colors)root.style.removeProperty(key);
 root.dataset.theme=mode;root.classList.toggle('dark',mode==='dark');root.style.colorScheme=mode;
}
// The SDK's palette follows data-theme, not the browser color-scheme alone.
// Direct browser views follow OS changes; explicit host context is authoritative.
export function followSystemTheme(){
 const root=document.documentElement,query=matchMedia('(prefers-color-scheme:dark)');
 const update=()=>{if(!root.dataset.hostTheme)setTheme(root,query.matches?'dark':'light')};
 update();query.addEventListener('change',update);
}
export function applyHostTheme(context:any){
 if(!context||typeof context!=='object')return;
 const root=document.documentElement;
 if(context.theme==='dark'||context.theme==='light'){root.dataset.hostTheme='1';setTheme(root,context.theme)}
 const vars=context.styles?.variables;if(!vars||typeof vars!=='object')return;
 for(const k of colors){if(!Object.hasOwn(vars,k))continue;const v=vars[k];if(typeof v==='string'&&v.length<=128&&CSS.supports('color',v)&&!/[;{}]|url\s*\(/i.test(v))root.style.setProperty(k,v);else root.style.removeProperty(k)}
 const font=vars['--font-sans'];if(typeof font==='string'&&font.length<=192&&CSS.supports('font-family',font)&&!/[;{}()]/.test(font))root.style.setProperty('--font-sans',font)
}
