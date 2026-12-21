-- Shared handbook quests, skill-stone sources and evolution branches.
local records=require('Module:Codex/Records')
local p={}
local names={['手册']='图鉴手册',['进化']='图鉴进化链'}
local volumes,loaded={}, {}
local data={Handbooks={},SkillStoneTopics={},Evolutions={},ReferencePages={['手册']={},['进化']={}}}
local function list(value)
    local out={}
    for item in (value or ''):gsub('；','\n'):gmatch('[^\n]+') do
        table.insert(out,mw.text.trim(item))
    end
    return out
end
local function book(r,catalog)
    local key=r['手册键']
    local result={entry_name=r['条目名'],title=r['称呼'],habitat=r['栖息情况'] or '',areas=list(r['区域']),topics={}}
    for row in records.rows(r['课题'],'图鉴课题记录') do
        local topic={id=row['课题键'],progress_id=row['进度键'],text=row['说明'],target=tonumber(row['目标']),rewards={}}
        for reward in records.rows(row['奖励'],'图鉴课题奖励') do
            table.insert(topic.rewards,{name=reward['名称'],count=tonumber(reward['数量']),kind=reward['类型'],icon=reward['图标']})
        end
        table.insert(result.topics,topic)
        if row['技能石'] then
            local skill=records.key('skill',row['技能石'])
            local id=records.key('pet',row['来源形态'] or '')
            local pet=id and catalog[id]
            local prize=topic.rewards[tonumber(row['技能石奖励序号'])]
            if skill and pet and prize then
                local sources=data.SkillStoneTopics
                sources[skill]=sources[skill] or {}
                table.insert(sources[skill],{handbook_id=key,pet_id=id,pet_name=pet.name,head=pet.image.head,
                    stone_icon=prize.icon,topic=topic.text,topic_id=topic.id})
            end
        end
    end
    data.Handbooks[key]=result
    return {key}
end
local function members(source,catalog)
    local result={}
    for row in records.rows(source,'图鉴进化成员') do
        local id=records.key('pet',row['形态'] or '')
        local pet=id and catalog[id]
        if pet then
            local types=list(row['进化图系别'])
            local image=pet.image or {}
            table.insert(result,{id=id,title=pet.title,name=pet.name,stage=pet.stage,form=pet.form,
                head=image.head,illustration=image.illustration,types=types[1] and types or pet.types,
                level=tonumber(row['等级']),cond=row['条件'],item=row['道具']})
        end
    end
    return result
end
local function evolution(r,catalog)
    local branches={}
    for row in records.rows(r['分支'],'图鉴进化分支') do
        table.insert(branches,{name=row['名称'],chain=members(row['进化顺序'],catalog),lord_branches=members(row['首领分支'],catalog)})
    end
    local keys=list(r['进化链键'])
    for _,key in ipairs(keys) do data.Evolutions[key]=branches end
    return keys
end
local function load(kind,catalog)
    if loaded[kind] then return end
    if not volumes['手册'] then
        volumes={['手册']={},['进化']={}}
        for row in records.rows(records.source('模板:图鉴资料分册目录'),'图鉴资料分册') do
            local group=volumes[row['类型']]
            if group then table.insert(group,'模板:'..names[row['类型']]..'/'..row['分册']) end
        end
    end
    local tag=kind=='手册' and '图鉴手册记录' or '图鉴进化记录'
    local parse=kind=='手册' and book or evolution
    for _,title in ipairs(volumes[kind]) do
        local body='\n'..records.source(title)..'\n== END ==\n'
        local _,finish,heading=body:find('\n==%s*([^=\n]-)%s*==[ \t]*\n')
        while finish do
            local nextStart,nextEnd,nextHeading=body:find('\n==%s*([^=\n]-)%s*==[ \t]*\n',finish)
            if not nextStart then break end
            for record in records.rows(body:sub(finish,nextStart-1),tag) do
                local ref=title..'#'..heading
                for _,key in ipairs(parse(record,catalog)) do data.ReferencePages[kind][key]=ref end
            end
            finish,heading=nextEnd,nextHeading
        end
    end
    loaded[kind]=true
end
function p.get(name,catalog)
    if name=='EvolutionConditions' then
        if not data[name] then
            local conditions={}
            for row in records.rows(records.source('模板:图鉴进化条件'),'图鉴进化条件行') do
                local first,last=row['起点'],row['终点']
                if first and last then conditions[first]=conditions[first] or {};conditions[first][last]=row['附加条件'] end
            end
            data[name]=conditions
        end
    else
        if name~='Evolutions' then load('手册',catalog) end
        if name=='Evolutions' or name=='ReferencePages' then load('进化',catalog) end
    end
    return data[name]
end
return p