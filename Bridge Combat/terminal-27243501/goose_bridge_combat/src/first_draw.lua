-- 8.0.1 .5: the first weapon draw after enabling.
-- Entering the mission context leaves the diver unarmed, and a moment later the game draws slot 1 by itself. A weapon
-- key pressed in that gap is lost (the harness saw two key 2 presses end on slot 1). So when apply finishes and the
-- inventory row is still unarmed, select slot 1 right away through the same setter cleanup uses for slot 0; a later
-- key then switches normally. A row already on a slot (the player picked one) is left alone. Bridge reads no keys.
-- One attempt per lease: a call whose result is unknown is never replayed.
local M={}
local SELECT={0xa0f4a0,'void (*)(void *, uint32_t, uint32_t)','40555741554881ec800000003b15763b61028bfa418be84c8be9'}
local function word(s)local a,b,c,d=s:byte(1,4);return a+b*256+c*65536+d*16777216 end
local function pointer(s)local v=0;for i=8,1,-1 do v=v*256+s:byte(i)end;return v end
function M.new(io,ffi)
    local select_slot
    return function(view,lease)
        if lease.first_draw then return lease.first_draw end
        lease.first_draw='attempted'
        local function read(at,n)local v=assert(io.read(at,n));assert(#v==n,'First draw memory is unreadable');return v end
        local inventory=pointer(read(view.game+0x2ec4b68,8))
        local row=assert(io.hashmap(inventory+0x28,view.avatar),'First draw inventory row unavailable')
        assert(row<1048576 and row<word(read(inventory+0x18,4)),'First draw inventory row changed')
        assert(pointer(read(pointer(read(inventory+0x40,8))+row*8,8))==view.ep,'First draw actor changed')
        local slot_at=pointer(read(inventory+0x50,8))+row*0x38+0x24
        local current=word(read(slot_at,4))
        if current~=0 then lease.first_draw='kept slot '..current;return lease.first_draw end
        select_slot=select_slot or assert(io.native(view.game+SELECT[1],SELECT[2],SELECT[3],'BRIDGE_FIRST_DRAW'))
        ffi=ffi or require('ffi')
        select_slot(ffi.cast('void *',inventory),view.avatar,1)
        lease.first_draw='drew slot 1'
        return lease.first_draw
    end
end
return M
