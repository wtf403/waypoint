import {linkHost,type LearningLibrary} from './learning-contract';
const fold=(s:string)=>s.normalize('NFKC').toLowerCase().trim();
export function findLearning(library:LearningLibrary,query:string){
 const terms=fold(query.slice(0,120)).split(/\s+/).filter(Boolean);
 const folderNames=new Map(library.folders.map(f=>[f.id,f.title]));
 const matches=(s:string)=>{const hay=fold(s);return terms.every(term=>hay.includes(term))};
 return !terms.length?null:{
   folders:library.folders.filter(f=>matches(f.title)),
   items:library.items.filter(i=>matches([i.title,folderNames.get(i.folderId)??'',i.kind,linkHost(i.url)].join(' '))),
 };
}
