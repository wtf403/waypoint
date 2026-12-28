import {z} from "zod";
/** Fixed disconnected response. Never accept arbitrary health, provider or account records in this lane. */
export const previewSchema=z.strictObject({schemaVersion:z.literal(1),mode:z.literal("source-preview"),status:z.literal("disconnected")});
export const previewResult={schemaVersion:1,mode:"source-preview",status:"disconnected"} as const;
export function parsePreview(value:unknown):boolean {
  try {
    if(!value||typeof value!=="object"||Array.isArray(value))return false;
    const proto=Object.getPrototypeOf(value);
    if(proto!==Object.prototype&&proto!==null)return false;
    const fields=Object.getOwnPropertyDescriptors(value);
    const keys=["schemaVersion","mode","status"] as const;
    if(Reflect.ownKeys(fields).length!==keys.length||!keys.every(k=>Object.hasOwn(fields,k)&&Object.hasOwn(fields[k],"value")&&fields[k].enumerable))return false;
    return previewSchema.safeParse(Object.fromEntries(keys.map(k=>[k,fields[k].value]))).success;
  }catch{return false}
}
export const tabs=[
  ["today","Home","No authorized Waypoint connection."],
  ["goals","Goals","Goals aren't connected."],
  ["tasks","Reminders","Apple Reminders is not connected."],
  ["calendar","Calendar","Calendar isn't connected."],
  ["memory","Memory","Mem0 isn't connected."],
  ["health","Health","Health is not connected. No measurements loaded."],
  ["learning","Learning","Learning library isn't connected."],
] as const;
