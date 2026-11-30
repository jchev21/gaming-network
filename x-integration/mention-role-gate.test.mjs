import assert from 'node:assert/strict';
import fs from 'node:fs/promises';
import os from 'node:os';
import path from 'node:path';
import http from 'node:http';
import {createLobbyApi} from './lobby-api.mjs';
import {createMentionRoleGate,resolveAffiliateRoleId} from './mention-role-gate.mjs';

const MEMBER='2222222222222222222',AFF='3333333333333333333';
const deny=code=>Object.assign(new Error(code),{code,status:403});
// roles per X user; 'down' simulates lookup failure
const roles={'10001':[MEMBER,AFF],'10002':[MEMBER],'10003':[AFF],'10004':[],'10006':'down'};
const calls=[];
const statusClient={enabled:true,memberRoleId:MEMBER,checkRole:async(x,role)=>{
 calls.push([x,role]);const r=roles[x];
 if(r==='down')throw Object.assign(new Error('x'),{code:'MEMBER_CHECK_UNAVAILABLE',status:503});
 if(!r)throw deny('HUB_MEMBER_ROLE_REQUIRED'); // unlinked account
 if(!r.includes(role))throw deny('HUB_MEMBER_ROLE_REQUIRED');
 return {xUserId:x,member:true};
}};
const gate=createMentionRoleGate({statusClient,env:{AFFILIATE_ROLE_ID:AFF}});
const code=async(x)=>{try{await gate.authorize(x);return 'ok'}catch(e){return e.code+':'+e.status}};
assert.equal(await code('10001'),'ok','both roles');
assert.equal(await code('10002'),'AFFILIATE_ROLE_REQUIRED:403','member only');
assert.equal(await code('10003'),'HUB_MEMBER_ROLE_REQUIRED:403','affiliate only');
assert.equal(await code('10004'),'HUB_MEMBER_ROLE_REQUIRED:403','neither');
assert.equal(await code('10005'),'HUB_MEMBER_ROLE_REQUIRED:403','unlinked');
assert.equal(await code('10006'),'MENTION_ROLE_CHECK_UNAVAILABLE:503','lookup failure');
assert.equal(await code('abc'),'MENTION_AUTHOR_INVALID:403');
// Config: never inferred; malformed, conflicting or Member-equal IDs fail closed.
for(const env of [{AFFILIATE_ROLE_ID:'x'},{AFFILIATE_ROLE_ID:AFF,DISCORD_AFFILIATE_ROLE_ID:'4444444444444444444'},{AFFILIATE_ROLE_ID:MEMBER}]){
 const g=createMentionRoleGate({statusClient,env});
 assert.equal(g.enabled,false);assert.equal(await g.authorize('10001').catch(e=>e.code),'MENTION_ROLE_GATE_UNAVAILABLE');
}
assert.equal(resolveAffiliateRoleId({}),null);
assert.equal(createMentionRoleGate({statusClient:{enabled:false},env:{AFFILIATE_ROLE_ID:AFF}}).enabled,false);
// No local ID: resolve from the bot's role map; refuse when it is missing or disagrees.
let map={memberRoleId:MEMBER,affiliateRoleId:AFF},mapCalls=0;
const mapped={...statusClient,fetchRoleMap:async()=>{mapCalls++;return map}};
let g2=createMentionRoleGate({statusClient:mapped,env:{}});
assert.equal(await g2.authorize('10001').then(()=>'ok'),'ok','resolved via bot');
await g2.authorize('10001');assert.equal(mapCalls,1,'cached after success');
assert.equal(await createMentionRoleGate({statusClient:mapped,env:{}}).authorize('10002').catch(e=>e.code),'AFFILIATE_ROLE_REQUIRED');
for(const bad of [null,{memberRoleId:MEMBER,affiliateRoleId:MEMBER},{memberRoleId:'9999999999999999999',affiliateRoleId:AFF}]){
 map=bad;
 assert.equal(await createMentionRoleGate({statusClient:mapped,env:{}}).authorize('10001').catch(e=>e.code),'MENTION_ROLE_CHECK_UNAVAILABLE');
}
map={memberRoleId:MEMBER,affiliateRoleId:AFF};
assert.equal(await createMentionRoleGate({statusClient:mapped,env:{AFFILIATE_ROLE_ID:'4444444444444444444'}}).authorize('10001').catch(e=>e.code),'MENTION_ROLE_CHECK_UNAVAILABLE','config disagrees with bot');
assert.equal(await createMentionRoleGate({statusClient:mapped,env:{AFFILIATE_ROLE_ID:AFF}}).authorize('10001').then(()=>'ok'),'ok');

// Lobby API: all mention-to-game paths.
const dir=await fs.mkdtemp(path.join(os.tmpdir(),'gn-mention-'));
const origin='https://example.test';
const auth={authenticated:r=>r.headers['x-test-user']?{id:r.headers['x-test-user'],username:'u'+r.headers['x-test-user']}:null};
const pending=[1,2,3,4,5,6,7].map(i=>({post_id:'90'+i,author_id:'1000'+(i<=6?i:1),status:'awaiting_review'}));
pending[6].author_id='10001'; // duplicate mention from an eligible author
const build=(mentionAuthorized)=>createLobbyApi({dataDir:dir,auth,mentions:{pending},adminToken:'adm',moderatorXId:'555',publicOrigin:origin,now:()=>100000,mentionAuthorized});
const api=await build(gate.authorize);
const server=http.createServer(async(q,s)=>{if(!(await api.handle(q,s,new URL(q.url,'http://x'))))s.writeHead(404).end()});
await new Promise(r=>server.listen(0,'127.0.0.1',r));
const base='http://127.0.0.1:'+server.address().port;
const call=async(url,body,hdr={})=>{const r=await fetch(base+url,{method:'POST',headers:{origin,'content-type':'application/json',...hdr},body:JSON.stringify(body)});return{status:r.status,json:await r.json()}};
const adminInvite=p=>call('/admin/invites',{post_id:p},{authorization:'Bearer adm'});
const modInvite=p=>call('/api/moderation/approve',{post_id:p},{'x-test-user':'555'});
const game={game:'arcade-runner',platform:'web',mode:'first',seats:2,roundSeconds:30,title:'Mention game'};
const token=r=>new URL(r.json.setupUrl).searchParams.get('invite');
try{
 assert.equal((await adminInvite('901')).status,201,'admin path both roles');
 assert.equal((await modInvite('902')).status,403,'moderator path member only');
 assert.equal((await adminInvite('902')).json.error,'AFFILIATE_ROLE_REQUIRED');
 assert.equal((await adminInvite('903')).json.error,'HUB_MEMBER_ROLE_REQUIRED');
 assert.equal((await adminInvite('904')).status,403);
 assert.equal((await adminInvite('905')).status,403,'unlinked');
 assert.equal((await adminInvite('906')).status,503,'lookup failure');
 const mod=await modInvite('901');assert.equal(mod.status,201,'moderator path both roles');
 // Creation time: roles re-verified; revocation after invite blocks the game.
 roles['10001']=[MEMBER];
 const blocked=await call('/api/lobbies',{...game,inviteToken:token(mod)},{'x-test-user':'10001'});
 assert.equal(blocked.status,403);
 roles['10001']='down';
 assert.equal((await call('/api/lobbies',{...game,inviteToken:token(mod)},{'x-test-user':'10001'})).status,503);
 roles['10001']=[MEMBER,AFF];
 const made=await call('/api/lobbies',{...game,inviteToken:token(mod)},{'x-test-user':'10001'});
 assert.equal(made.status,201,JSON.stringify(made.json));
 // Duplicate mention: a second invite or creation for the same post is refused.
 assert.equal((await adminInvite('901')).status,409);
 assert.equal((await call('/api/lobbies',{...game,inviteToken:token(mod)},{'x-test-user':'10001'})).status,403,'invite single use');
 const saved=JSON.parse(await fs.readFile(path.join(dir,'x-lobbies.json'),'utf8'));
 assert.equal(Object.keys(saved.lobbies).length,1,'only the eligible mention made a game');
 // Fail closed when no gate is wired.
 const closed=await createLobbyApi({dataDir:dir,auth,mentions:{pending},adminToken:'adm',publicOrigin:origin,now:()=>100000});
 let status;await closed.handle({method:'POST',url:'/admin/invites',headers:{authorization:'Bearer adm',origin,'content-type':'application/json'},
  async *[Symbol.asyncIterator](){yield Buffer.from('{"post_id":"903"}')}},{writeHead(c){status=c},end(){}},new URL('http://x/admin/invites'));
 assert.equal(status,503);
 console.log('Mention Member+Affiliate gate tests passed');
}finally{await new Promise(r=>server.close(r));await fs.rm(dir,{recursive:true,force:true})}
