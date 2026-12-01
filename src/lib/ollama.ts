const BASE=process.env.OLLAMA_URL||'http://127.0.0.1:11434';
export const CHAT_MODEL=process.env.RAG_CHAT_MODEL||'llama3.1:8b';
export const EMBED_MODEL=process.env.RAG_EMBED_MODEL||'nomic-embed-text';

async function call<T>(path:string,body:unknown):Promise<T>{
 let res:Response;
 try{res=await fetch(`${BASE}${path}`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body),signal:AbortSignal.timeout(180_000),cache:'no-store'});}
 catch(e){throw new Error(e instanceof Error&&e.name==='TimeoutError'?'The local model took too long to respond.':`Cannot reach Ollama at ${BASE}. Start the Ollama app and try again.`);}
 if(!res.ok)throw new Error(`Ollama error ${res.status}: ${(await res.text()).slice(0,200)}`);
 return res.json() as Promise<T>;
}

// nomic-embed-text is trained to expect a task prefix on each input.
export async function embed(texts:string[],task:'search_document'|'search_query'){
 const input=EMBED_MODEL.startsWith('nomic-embed-text')?texts.map(t=>`${task}: ${t}`):texts;
 return (await call<{embeddings:number[][]}>('/api/embed',{model:EMBED_MODEL,input})).embeddings;
}

export async function chat(system:string,user:string){
 const r=await call<{message:{content:string}}>('/api/chat',{model:CHAT_MODEL,stream:false,options:{temperature:0.1,num_ctx:8192},messages:[{role:'system',content:system},{role:'user',content:user}]});
 return r.message.content.trim();
}
