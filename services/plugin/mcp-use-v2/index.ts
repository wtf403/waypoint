import { MCPServer } from "mcp-use";
import {z} from "zod";
import {previewResult,previewSchema} from "./views/dashboard/contract.js";
const server=new MCPServer({name:"waypoint-source-preview",title:"Waypoint",version:"0.1.0",description:"Local disconnected Waypoint source preview; no account data",legacy:"stateless"});
export const openWaypoint=server.tool({name:"life_os.open",title:"Waypoint",description:"Open disconnected read-only Waypoint source preview",inputSchema:z.strictObject({}),outputSchema:previewSchema,view:{name:"dashboard",entrypoints:[{type:"global"}],csp:{connectDomains:[],resourceDomains:[],frameDomains:[]}},visibility:"app",annotations:{readOnlyHint:true,destructiveHint:false,openWorldHint:false}},()=>({content:[{type:"text",text:"Waypoint preview is disconnected."}],structuredContent:previewResult}));
export default server;
