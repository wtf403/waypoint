import {test,expect} from 'bun:test';
import {applyHostTheme,followSystemTheme} from './web/apps-sdk-ui/src/appearance';

function fixture(initialDark=false){
 const saved=new Map(['document','matchMedia','CSS'].map(key=>[key,Object.getOwnPropertyDescriptor(globalThis,key)]));
 const palette=new Map<string,string>(),classes=new Set<string>(),dataset:Record<string,string>={};
 const style={colorScheme:'',setProperty:(key:string,value:string)=>palette.set(key,value),removeProperty:(key:string)=>palette.delete(key)};
 const root={dataset,style,classList:{toggle:(key:string,on:boolean)=>on?classes.add(key):classes.delete(key)}};
 let listener:()=>void=()=>{};const query={matches:initialDark,addEventListener:(name:string,fn:()=>void)=>{expect(name).toBe('change');listener=fn}};
 Object.defineProperty(globalThis,'document',{value:{documentElement:root},configurable:true});
 Object.defineProperty(globalThis,'matchMedia',{value:()=>query,configurable:true});
 Object.defineProperty(globalThis,'CSS',{value:{supports:()=>true},configurable:true});
 return {dataset,style,classes,palette,system:(dark:boolean)=>{query.matches=dark;listener()},close:()=>{for(const [k,v] of saved){if(v)Object.defineProperty(globalThis,k,v);else Reflect.deleteProperty(globalThis,k)}}};
}
test('standalone appearance starts in OS theme and follows live OS changes',()=>{
 const f=fixture(true);try{followSystemTheme();expect(f.dataset.theme).toBe('dark');expect(f.classes.has('dark')).toBe(true);expect(f.style.colorScheme).toBe('dark');
 applyHostTheme({styles:{variables:{'--color-text-primary':'#fff'}}});expect(f.palette.get('--color-text-primary')).toBe('#fff');
 f.system(false);expect(f.dataset.theme).toBe('light');expect(f.classes.has('dark')).toBe(false);expect(f.palette.has('--color-text-primary')).toBe(false);
 }finally{f.close()}
});
test('explicit host appearance takes precedence; different theme drops stale palette and retains only fresh validated values',()=>{
 const f=fixture(false);try{followSystemTheme();applyHostTheme({theme:'light',styles:{variables:{'--color-text-primary':'#121212','--color-background-primary':'#fafafa','--font-sans':'system-ui'}}});
 f.system(true);expect(f.dataset.theme).toBe('light');expect(f.palette.get('--color-text-primary')).toBe('#121212');
 applyHostTheme({theme:'dark',styles:{variables:{'--color-text-secondary':'#bfbfbf'}}});expect(f.dataset.theme).toBe('dark');expect(f.classes.has('dark')).toBe(true);
 expect(f.palette.has('--color-text-primary')).toBe(false);expect(f.palette.has('--color-background-primary')).toBe(false);expect(f.palette.get('--color-text-secondary')).toBe('#bfbfbf');expect(f.palette.get('--font-sans')).toBe('system-ui');
 applyHostTheme({styles:{variables:{'--color-text-secondary':'url(example)','--not-allowed':'#fff'}}});expect(f.palette.has('--color-text-secondary')).toBe(false);expect(f.palette.has('--not-allowed')).toBe(false);
 f.system(false);expect(f.dataset.theme).toBe('dark');
 }finally{f.close()}
});
