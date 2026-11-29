export type Meal = 'Breakfast' | 'Lunch' | 'Snacks' | 'Dinner';
export type Food = { id:string; date:string; meal:Meal; name:string; serving:string; calories:number; protein:number; carbs:number; fat:number; fibre:number };
export type Weight = { date:string; kg:number };
export type Targets = { calories:number; protein:number; carbs:number; fat:number; fibre:number };
export type Profile = { startingWeight:number; heightCm:number; targetWeight:number };
export type Snapshot = { foods:Food[]; weights:Weight[]; targets:Targets; profile:Profile };
const DB='bulk-tracker', STORE='records';
const defaults:Snapshot={foods:[],weights:[],targets:{calories:2550,protein:120,carbs:370,fat:65,fibre:30},profile:{startingWeight:64,heightCm:183,targetWeight:67}};
function openDB():Promise<IDBDatabase>{return new Promise((resolve,reject)=>{const req=indexedDB.open(DB,1);req.onupgradeneeded=()=>req.result.createObjectStore(STORE);req.onsuccess=()=>resolve(req.result);req.onerror=()=>reject(req.error);});}
export async function load():Promise<Snapshot>{const db=await openDB();return new Promise((resolve,reject)=>{const req=db.transaction(STORE).objectStore(STORE).get('snapshot');req.onsuccess=()=>{const saved=req.result??{};resolve({...defaults,...saved,targets:{...defaults.targets,...saved.targets},profile:{...defaults.profile,...saved.profile}})};req.onerror=()=>reject(req.error);});}
export async function save(data:Snapshot){const db=await openDB();return new Promise<void>((resolve,reject)=>{const tx=db.transaction(STORE,'readwrite');tx.objectStore(STORE).put(data,'snapshot');tx.oncomplete=()=>resolve();tx.onerror=()=>reject(tx.error);});}
