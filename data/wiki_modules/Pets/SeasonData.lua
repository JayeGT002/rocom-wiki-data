-- 公开图鉴读 Wiki 可重建的定义和关系。
local p={}
local Records=require('Module:Codex/Records')
local cache,routes,skillRoutes={},nil,nil
local definitions,seasons
local function values(list)
    local out={}
    for item in list:gmatch('[^;]+') do out[#out+1]=mw.text.trim(item) end
    return out
end
function p.editSkill(source, fields)
    local row={}
    for k,v in pairs(source) do row[k]=v end
    if fields['技能名称'] and fields['技能名称']~='' then row.name=fields['技能名称'] end
    if fields['系别'] ~= nil then row.element=fields['系别'] end
    if fields['分类'] ~= nil then
        local c=fields['分类']
        local attack=c=='魔攻' or c=='物攻'
        row.category=attack and '攻击' or c
        row.damage_class=attack and c or nil
    end
    if fields['威力'] ~= nil then
        local power=fields['威力']
        row.power_text=power~='' and power or nil
        row.power=tonumber(power) or tonumber(fields['基础威力']) or (fields['基础威力']==nil and power==source.power_text and source.power or nil)
    end
    if fields['能耗'] ~= nil then
        local cost=fields['能耗']
        local lo,hi=cost:gsub('–','-'):match('^(%d+)%s*%-%s*(%d+)$')
        row.energy_min, row.energy_max=tonumber(lo),tonumber(hi)
        row.energy=tonumber(cost) or (cost~='' and cost or nil)
    end
    if fields['技能效果'] ~= nil then row.desc=fields['技能效果'] end
    if fields['风味文本'] ~= nil then row.flavor=fields['风味文本']~='' and fields['风味文本'] or nil end
    if fields['技能图标'] ~= nil then row.icon=fields['技能图标'] end
    if fields['图鉴标签'] ~= nil then row.catalog_tags=values((fields['图鉴标签']:gsub('；',';'))) end
    if fields['近期调整'] ~= nil then row.catalog_recent=fields['近期调整']=='是' end
    if fields['特性名称'] ~= nil then row.name=fields['特性名称'] end
    if fields['特性效果'] ~= nil then row.desc=fields['特性效果'] end
    if fields['特性图标'] ~= nil then row.icon=fields['特性图标'] end
    if fields['术语引用'] ~= nil then
        row.desc_notes={}
        for _,ref in ipairs(values((fields['术语引用']:gsub('；',';')))) do
            local id,label=ref:match('^([^=]+)=(.+)$')
            if id then row.desc_notes[#row.desc_notes+1]={tonumber(id) or id,label}
            else row.desc_notes[#row.desc_notes+1]=tonumber(ref) or ref end
        end
    end
    if fields['机制资料页'] then
        row.effect_page=fields['机制资料页']
        row.effect_details=assert(fields['详细效果'],'机制资料缺失')
    end
    return row
end

local function wikiRecord(fields)
    local row={name=fields['页面标题'],page_title=fields['页面标题'],game_id=fields['游戏编号']}
    if fields['特性名称'] then row.category='特性';row.element='无系别';row.energy=0 end
    return p.editSkill(row, fields)
end

local definitionRows={}
function p.definition(key)
    if not key then return nil end
    if definitionRows[key] then return definitionRows[key] end
    local fields=Records.definition(key)
    local alias
    if not fields then
        alias=Records.directory().aliases[key]
        if not alias then return nil end
        fields=Records.definition(Records.registration()[alias.title].key)
    end
    local row=wikiRecord(fields)
    if alias then row.game_id=alias.game;row.alias_of=Records.registration()[alias.title].key end
    definitionRows[key]=row
    return row
end
function p.wikiSkill(title,kind)
    local item=Records.registration()[title]
    if item and item.trait==(kind=='trait') then return item.key,p.definition(item.key) end
end

local function loadDefinitions()
    local skills,origins={},{}
    for _,item in pairs(Records.registration()) do
        local fields=Records.definition(item.key)
        skills[item.key]=wikiRecord(fields)
        origins[item.key]=fields['登场赛季'] or ''
    end
    for key,alias in pairs(Records.directory().aliases) do
        local main=Records.registration()[alias.title].key
        local row={}
        for field,value in pairs(skills[main]) do row[field]=value end
        row.alias_of=main
        row.game_id=alias.game
        skills[key]=row
        origins[key]=origins[main]
    end
    definitions,seasons=skills,origins
end

local function learningRoutes() return Records.routes() end
function p.learningPage(setId)
    return learningRoutes().pages[setId]
end

local function petRelations(catalog)
    local routes,copy=learningRoutes(),{}
    for key,pet in pairs(catalog) do
        local setId=routes.pets[key]
        local feature=setId and routes.features[setId]
        if pet.learnset_id~=setId or pet.feature_skill_id~=feature then
            local row={}
            for name,value in pairs(pet) do row[name]=value end
            row.learnset_id=setId
            row.feature_skill_id=feature
            copy[key]=row
        else copy[key]=pet end
    end
    return copy
end

local function wikiData(name)
    if name=='Skills' or name=='SkillSeasons' then
        if not definitions then loadDefinitions() end
        return name=='Skills' and definitions or seasons
    elseif name=='Learnsets' then
        return Records.learnsets()
    elseif name=='Catalog' then
        return petRelations(mw.loadData('Module:Pets/EditableCatalog'))
    elseif name=='Types' or name=='Config' or name=='Choices' or name=='CatalogSeasons' or name=='ShinySeasons' then
        return mw.loadData('Module:Pets/EditableSettings')[name]
    elseif name=='Targets' or name=='Links' then
        return Records.directory()[name]
    elseif name=='History' then return Records.history()
    elseif name=='Terms' then return Records.terms()
    elseif name=='RankedSkillBans' then return Records.bans()
    elseif name=='Handbooks' or name=='SkillStoneTopics' or name=='Evolutions'
            or name=='ReferencePages' or name=='EvolutionConditions' then
        return require('Module:Codex/References').get(name,mw.loadData('Module:Pets/EditableCatalog'))
    elseif name=='Index' or name=='Overview' then
        return mw.loadData('Module:Pets/Editable'..name)
    end
    return {}
end

function p.get(name)
    if not cache[name] then
        cache[name]=wikiData(name)
    end
    return cache[name]
end
function p.learnset(key)
    return Records.learnset(key)
end
function p.handbook(key) return p.get('Handbooks')[key] end
function p.history(key)
    local history=p.get('History')
    return (history.pets or {})[key],history.versions
end
function p.title(label)
    if not routes then
        routes={}
        for kind,mapping in pairs(p.get('Targets')) do
            for key,title in pairs(mapping) do
                local row=p.get(kind=='pet' and 'Catalog' or 'Skills')[key]
                local name=kind=='pet' and row.title or row.name
                if routes[name] and routes[name]~=title then routes[name]=false
                elseif routes[name]==nil then routes[name]=title end
            end
        end
    end
    return routes[label] or label
end
function p.skillTitle(skill)
    if skill.page_title then return skill.page_title end
    if not skillRoutes then
        skillRoutes={};local targets=p.get('Targets')
        for _,kind in ipairs({'skill','trait'}) do
            for key,title in pairs(targets[kind] or {}) do
                local row=assert(p.get('Skills')[key],'缺少新赛季技能资料')
                assert(row.game_id,'缺少技能的游戏编号')
                assert(not skillRoutes[row.game_id] or skillRoutes[row.game_id]==title,'技能游戏编号冲突')
                skillRoutes[row.game_id]=title
            end
        end
    end
    return skillRoutes[skill.game_id] or skill.name
end
return p