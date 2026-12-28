/** Narrow synthetic inline widget permissions; no authentication or host identity changes. */
export const MAX_INLINE_BYTES = 512*1024;

export function onlyZeroDomains(meta: Record<string,unknown> | undefined):Record<string,unknown> {
  if(!meta || meta["openai/widgetCSP"]!==undefined) throw Error("Unexpected widget metadata");
  const ui=meta.ui;
  if(!ui||typeof ui!=="object"||Array.isArray(ui)||!("csp" in ui)) throw Error("Missing widget CSP");
  const csp=ui.csp;
  if(!csp||typeof csp!=="object"||Array.isArray(csp)||Object.keys(csp).some(k=>!["connectDomains","resourceDomains"].includes(k))) throw Error("Unexpected widget CSP");
  for(const key of ["connectDomains","resourceDomains"] as const){
    if(!(key in csp))throw Error("Missing generated domain lists");
    const domains=(csp as Record<string,unknown>)[key];
    if(!Array.isArray(domains)||!domains.every(domain=>typeof domain==="string"))throw Error("Unexpected generated domain list");
  }
  // Retain display mode, generated widget domain (when present), description,
  // and all other metadata. This may only remove permissions, never add any.
  return {...meta,ui:{...ui,csp:{connectDomains:[],resourceDomains:[],frameDomains:[]}}};
}
export function assertInlineHtml(text:string){
  if(Buffer.byteLength(text,"utf8")>MAX_INLINE_BYTES||!/^<!doctype html>/i.test(text)||!/<script type="module">/i.test(text)||!/<style(?:\s[^>]*)?>/i.test(text))throw Error("Expected bounded inline widget");
  if(/<(?:script|link|img|source|video|audio)\b[^>]*\b(?:src|href|srcset|poster)\s*=/i.test(text)||/<(?:iframe|object|embed|base)\b/i.test(text))throw Error("External widget asset reference forbidden");
}
