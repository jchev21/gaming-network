import assert from 'node:assert/strict';
import crypto from 'node:crypto';
import {createMemberStatusClient,statusSignature} from './member-status-client.mjs';

const xId='1111111111111111111', roleId='2222222222222222222';
const secret='s'.repeat(48);
const env={
  GN_DISCORD_MEMBER_GATE_ENABLED:'true',
  GN_MEMBER_GRANT_HMAC_SECRET:secret,
  GN_MEMBER_GRANT_URL:'http://discord-hub-bot.railway.internal:8787/internal/member-grant',
  DISCORD_MEMBER_ROLE_ID:roleId,
};
const auth={authenticated:req=>req.headers?.cookie==='verified-x-session'?{id:xId}:null};
const req={headers:{cookie:'verified-x-session'}};
let calls=[];
const fetchImpl=async(url,options)=>{
 calls.push({url,options});
 assert.equal(url,'http://discord-hub-bot.railway.internal:8787/internal/member-status');
 assert.equal(options.method,'POST');
 assert.equal(options.redirect,'error');
 const data=JSON.parse(options.body);
 assert.equal(data.x_user_id,xId);
 assert.equal(data.role_id,roleId);
 const timestamp=options.headers['X-GN-Timestamp'];
 const nonce=options.headers['X-GN-Nonce'];
 assert.equal(options.headers['X-GN-Signature'],
    statusSignature(secret,timestamp,nonce,xId,data.guild_id,roleId));
 return {ok:true,status:200,json:async()=>({authorized:true,code:'HUB_MEMBER_ACTIVE'})};
};
const client=createMemberStatusClient({env,auth,fetchImpl,now:()=>1760000000000});
assert.equal(client.enabled,true);
assert.deepEqual(await client.requireMember(req),{xUserId:xId,member:true});
assert.equal(calls.length,1);
assert.equal(createMemberStatusClient({env:{},auth}).enabled,false);
await assert.rejects(()=>client.requireMember({headers:{}}),{code:'X_SIGN_IN_REQUIRED'});
const noRole=createMemberStatusClient({env,auth,fetchImpl:async()=>({
  ok:false,status:403,json:async()=>({authorized:false,code:'NO_CONFIRMED_BINDING'})
})});
await assert.rejects(()=>noRole.requireMember(req),{code:'HUB_MEMBER_ROLE_REQUIRED'});
const noService=createMemberStatusClient({env,auth,fetchImpl:async()=>{throw Error('offline');}});
await assert.rejects(()=>noService.requireMember(req),{code:'MEMBER_CHECK_UNAVAILABLE'});
assert.throws(()=>createMemberStatusClient({
  env:{...env,GN_MEMBER_GRANT_URL:'https://attacker.example/internal/member-grant'},auth
}),/configured incorrectly/);
assert.notEqual(
 statusSignature(secret,'1760000000','n'.repeat(24),xId,'1566290427366080612',roleId),
 crypto.createHmac('sha256',secret).update(xId).digest('hex')
);
console.log('Signed Hub Member role status tests passed');
{
 const {createMemberStatusClient:mk,roleMapSignature:sig}=await import('./member-status-client.mjs');
 let seen;
 const c=mk({auth:{authenticated:()=>null},env:{GN_DISCORD_MEMBER_GATE_ENABLED:'true',GN_MEMBER_GRANT_HMAC_SECRET:secret,
  DISCORD_MEMBER_ROLE_ID:roleId,GN_MEMBER_GRANT_URL:'http://bot.railway.internal:8787/internal/member-grant'},
  now:()=>1760000000000,
  fetchImpl:async(u,o)=>{seen={u,o};return {ok:true,json:async()=>({member_role_id:roleId,affiliate_role_id:'3333333333333333333'})}}});
 const m=await c.fetchRoleMap();
 assert.equal(seen.u,'http://bot.railway.internal:8787/internal/role-map');
 assert.equal(seen.o.headers['X-GN-Signature'],sig(secret,'1760000000',seen.o.headers['X-GN-Nonce'],'1566290427366080612'));
 assert.deepEqual(m,{memberRoleId:roleId,affiliateRoleId:'3333333333333333333'});
 const bad=mk({auth:{authenticated:()=>null},env:{GN_DISCORD_MEMBER_GATE_ENABLED:'true',GN_MEMBER_GRANT_HMAC_SECRET:secret,
  DISCORD_MEMBER_ROLE_ID:roleId,GN_MEMBER_GRANT_URL:'http://bot.railway.internal:8787/internal/member-grant'},
  fetchImpl:async()=>({ok:false,status:409,json:async()=>({})})});
 assert.equal(await bad.fetchRoleMap(),null);
 console.log('Role map client tests passed');
}
