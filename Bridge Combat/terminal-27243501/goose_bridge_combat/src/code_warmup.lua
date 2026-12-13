-- Code page survey for Bridge Combat (was the code warm-up up to 26926980). game.dll keeps code pages encrypted
-- (PAGE_NOACCESS) until the game first runs them. Earlier builds executed one `ret` on each cold page to make the game
-- decrypt it; that ran code Bridge could not read first, so it is gone (8.0.1). Every listed page is only read through
-- ReadProcessMemory: a page that reads and holds the expected bytes is ready, one that differs is logged, and one that
-- does not read yet is left for the game to run; the feature that needs it waits and says why.
-- Import does nothing. new() binds nothing. step() looks at up to eight sites per call.
local M={}
local DECLARATIONS=[[
    typedef struct BridgeWarm_Region {
        uint64_t base, allocation_base;
        uint32_t allocation_protection;
        uint16_t partition, reserved;
        uint64_t size;
        uint32_t state, protection, type, padding;
    } BridgeWarm_Region;
    void *BridgeWarm_GetModuleHandleA(const char *name) __asm__("GetModuleHandleA");
    void *BridgeWarm_GetCurrentProcess(void) __asm__("GetCurrentProcess");
    int BridgeWarm_ReadProcessMemory(void *process, const void *address, void *buffer, size_t size, size_t *done) __asm__("ReadProcessMemory");
    size_t BridgeWarm_VirtualQuery(const void *address, BridgeWarm_Region *region, size_t size) __asm__("VirtualQuery");
    typedef void (*BridgeWarm_Touch)(void);
]]
local MEM_COMMIT,PAGE_NOACCESS,MEM_IMAGE,MEM_MAPPED=0x1000,0x1,0x1000000,0x40000
local function unhex(s)return(s:gsub('%x%x',function(x)return string.char(tonumber(x,16))end))end
function M.new(options)
    options=options or{}
    local sites=assert(options.sites,'Warm-up sites required')
    local log=options.log or function()end
    local self={done=false,index=0,total=#sites.sites,warm=0,touched=0,failed={}}
    local ffi,kernel,base,process,buffer,done,region
    local function bind()
        ffi=require('ffi')
        if not pcall(ffi.typeof,'BridgeWarm_Touch')then ffi.cdef(DECLARATIONS)end
        kernel=ffi.C
        local handle=kernel.BridgeWarm_GetModuleHandleA('game.dll')
        assert(handle~=nil,'game.dll is not loaded')
        base=tonumber(ffi.cast('uintptr_t',handle))
        process=kernel.BridgeWarm_GetCurrentProcess()
        buffer,done,region=ffi.new('uint8_t[64]'),ffi.new('size_t[1]'),ffi.new('BridgeWarm_Region[1]')
        local function read(at,n)
            done[0]=0
            if kernel.BridgeWarm_ReadProcessMemory(process,ffi.cast('const void *',at),buffer,n,done)==0 or tonumber(done[0])~=n then return nil end
            return ffi.string(buffer,n)
        end
        -- No build identity: each readable page is checked by its own bytes below.
        self.read=read
    end
    local function finish()
        self.done=true
        local summary=('Code pages: %d ready, %d still encrypted (left for the game to run)%s'):format(self.warm,self.cold or 0,
            #self.failed>0 and('; %d failed: %s'):format(#self.failed,table.concat(self.failed,', ',1,math.min(#self.failed,4)))or'')
        log(summary);self.summary=summary
        return true
    end
    -- Reads only. Returns true once every site was looked at.
    function self:step()
        if self.done then return true end
        if not base then bind()end
        for _=1,8 do
            self.index=self.index+1
            local site=sites.sites[self.index]
            if not site then return finish()end
            local page,ret,expected=site[1],site[2],unhex(site[3])
            assert(ret>=page and ret<page+4096 and #expected==8,'Malformed warm-up site')
            local got=self.read(base+ret,8)
            if got==expected then self.warm=self.warm+1
            elseif got~=nil then self.failed[#self.failed+1]=('+0x%x differs'):format(ret)
            else self.cold=(self.cold or 0)+1 end
        end
        return false
    end
    function self:status()
        if self.done then return self.summary end
        return ('Code warm-up: %d of %d pages'):format(self.index,self.total)
    end
    return self
end
return M
