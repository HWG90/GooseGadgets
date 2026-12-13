-- 8.0.1 .5: src/first_draw.lua against synthetic inventory memory. No game process.
local root=assert(BRIDGE_COMBAT_TEST_ROOT)
local M=dofile(root..'/src/first_draw.lua')
local passed=0
local function test(name,fn)fn();passed=passed+1;print('PASS '..name)end
local function eq(a,b,m)if a~=b then error((m or 'mismatch')..': '..tostring(a)..' ~= '..tostring(b),2)end end
local function le(v,n)local t={};for i=1,n do t[i]=string.char(v%256);v=math.floor(v/256)end;return table.concat(t)end
local G,INV,DESC,ROWS,EP,AVATAR=0x10000000,0x20000000,0x20001000,0x20002000,0x30000000,77
local FP='40555741554881ec800000003b15763b61028bfa418be84c8be9'
local function world(slot)
    local w={mem={},calls={},natives=0}
    function w.put(at,s)for i=1,#s do w.mem[at+i-1]=s:byte(i)end end
    w.put(G+0x2ec4b68,le(INV,8));w.put(INV+0x18,le(4,4));w.put(INV+0x40,le(DESC,8));w.put(INV+0x50,le(ROWS,8))
    w.put(DESC+2*8,le(EP,8));w.put(ROWS+2*0x38+0x24,le(slot,4))
    local io={}
    function io.read(at,n)local t={};for i=0,n-1 do local b=w.mem[at+i];if not b then return nil end;t[#t+1]=string.char(b)end;return table.concat(t)end
    function io.hashmap(at,key)eq(at,INV+0x28);eq(key,AVATAR);return 2 end
    function io.native(address,abi,fingerprint)
        eq(address,G+0xa0f4a0);eq(fingerprint,FP);w.natives=w.natives+1
        return function(inv,avatar,s)w.calls[#w.calls+1]={inv,avatar,s};w.put(ROWS+2*0x38+0x24,le(s,4))end
    end
    local ffi={cast=function(_,v)return v end}
    w.draw=M.new(io,ffi)
    w.view={game=G,avatar=AVATAR,ep=EP}
    return w
end
test('an unarmed row gets slot 1 at once',function()
    local w=world(0);local lease={}
    eq(w.draw(w.view,lease),'drew slot 1');eq(#w.calls,1);eq(w.calls[1][1],INV);eq(w.calls[1][2],AVATAR);eq(w.calls[1][3],1)
end)
test('a slot the player already picked is kept',function()
    for _,slot in ipairs({1,2,3})do
        local w=world(slot);eq(w.draw(w.view,{}),'kept slot '..slot);eq(#w.calls,0);eq(w.natives,0)
    end
end)
test('one attempt per lease, never replayed',function()
    local w=world(0);local lease={}
    w.draw(w.view,lease);w.put(ROWS+2*0x38+0x24,le(0,4))
    eq(w.draw(w.view,lease),'drew slot 1');eq(#w.calls,1)
    local failing=world(0);failing.put(DESC+2*8,le(EP+8,8));local l2={}
    eq(pcall(failing.draw,failing.view,l2),false);eq(failing.draw(failing.view,l2),'attempted');eq(#failing.calls,0)
end)
test('a new lease (re-enable) checks again',function()
    local w=world(0);w.draw(w.view,{});eq(w.draw(w.view,{}),'kept slot 1');eq(#w.calls,1)
end)
print('First draw fixtures: '..passed..' passed')
