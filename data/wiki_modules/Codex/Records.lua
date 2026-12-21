-- Read the editable template invocations themselves. getContent registers the
-- source revision as a parser dependency, including on a reverse lookup page.
local p = {}
local function trim(s)
    if s:find('^%s') then s=s:gsub('^%s+', '') end
    if s:find('%s$') then s=s:gsub('%s+$', '') end
    return s
end
local function read(title,optional)
    local page = mw.title.new(title)
    local body = page and page:getContent()
    if not body and optional then return '' end
    assert(body, '缺少站内资料：' .. title)
    return (body:gsub('<!%-%-.-%-%->', ''):gsub('<[Rr][Ee][Ff]%f[^%w][^>]-/%s*>', '')
        :gsub('<[Rr][Ee][Ff]%f[^%w][^>]*>.-</[Rr][Ee][Ff]%s*>', '')
        :gsub('<nowiki[^>]*>.-</nowiki%s*>', ''):gsub('<pre[^>]*>.-</pre%s*>', '')
        :gsub('<syntaxhighlight[^>]*>.-</syntaxhighlight%s*>', ''))
end

-- Skip other top-level templates (editorial notes may themselves cite records).
-- Shield nested templates and links before splitting named parameters.
local function records(body)
    local scan = body:gmatch('({%b{}})')
    return function()
        local record = scan()
        if record then
            local name, parameters = record:sub(3,-3):match('^%s*([^|}]-)%s*|(.*)$')
            return name or '', parameters or ''
        end
    end
end
local function fields(parameters)
    local nested = {}
    local function hide(s)
        nested[#nested+1] = s
        return '\1' .. #nested .. '\2'
    end
    if parameters:find('{{',1,true) then parameters = parameters:gsub('{%b{}}',hide) end
    if parameters:find('[[',1,true) then parameters = parameters:gsub('%[%b[]%]',hide) end
    local result = {}
    for name,value in parameters:gmatch('([^|=]+)=([^|]*)') do
        name=trim(name)
        if name~='' then
            if value:find('\1',1,true) then value=value:gsub('\1(%d+)\2',function(i) return nested[tonumber(i)] end) end
            result[name] = trim(value)
        end
    end
    return result
end
local function names(value)
    return ((value or ''):gsub('；','\n')):gmatch('[^\n]+')
end

p.source=read
function p.rows(body,tag)
    local iter=records(body or '')
    return function()
        for name,parameters in iter do
            if name==tag then return fields(parameters) end
        end
    end
end
local directory
local types = {['精灵']='pet',['技能']='skill',['特性']='trait'}
function p.directory()
    if directory then return directory end
    local d={Links={pet={},skill={},trait={}},Targets={pet={},skill={},trait={}},
             ids={pet={},skill={},trait={}},pages={},aliases={}}
    for tag,parameters in records(read('模板:图鉴学习表目录')) do
        if tag=='图鉴关系登记' then
            local r=fields(parameters)
            local key,title,kind=r['图鉴键'],r['条目'],types[r['类型']]
            if kind then
                d.Links[kind][key]=title
                d.ids[kind][title..'\31'..(r['同名编号'] or '')]=key
                if r['同名编号'] then d.aliases[key]={title=title,game=tonumber(r['同名编号'])} end
                if r['扩展条目']=='是' then d.Targets[kind][key]=title end
            elseif r['类型']=='学习表' then d.pages[key]='模板:图鉴学习表/'..title end
        end
    end
    directory=d
    return d
end

local sources, sets = {}, {}
local routes
local function tableSource(key)
    if not sources[key] then
        local page=p.directory().pages[key]
        if not page then return nil end
        for tag,parameters in records(read(page,true)) do
            if tag=='图鉴学习表' then sources[key]=fields(parameters);break end
        end
        sources[key]=sources[key] or {}
    end
    return sources[key]
end
function p.key(kind,title,variant)
    return p.directory().ids[kind][trim(title)..'\31'..(variant or '')]
end
function p.routes()
    if routes then return routes end
    local d=p.directory()
    local result={pets={},features={},pages=d.pages,Links=d.Links,Targets=d.Targets}
    for key in pairs(d.pages) do
        local r=tableSource(key)
        result.features[key]=p.key('trait',r['携带特性'] or '',r['特性编号'])
        for name in names(r['适用形态']) do
            local pet=p.key('pet',name)
            if pet then result.pets[pet]=key end
        end
    end
    routes=result
    return result
end
local groups={['自学']='native_skills',['血脉']='blood_skills',['技能石']='skill_stones',['传说']='legendary'}
function p.learnset(key)
    if sets[key] then return sets[key] end
    local r=tableSource(key)
    if not r then return nil end
    local set={feature_skill=p.key('trait',r['携带特性'] or '',r['特性编号'])}
    for cn,group in pairs(groups) do
        local rows={}
        local body=r[cn] or ''
        for tag,parameters in records(body) do
            if tag=='图鉴学习行' then
                local v=fields(parameters)
                local skill=p.key('skill',v['技能'] or '')
                if skill then rows[#rows+1]=group=='skill_stones' and skill or {skill=skill,level=tonumber(v['等级']),
                    stage=tonumber(v['阶段']),blood=v['血脉'],requires=v['条件']} end
            end
        end
        if group=='legendary' then set[group]=rows[1] else set[group]=rows end
    end
    sets[key]=set
    return set
end
function p.learnsets()
    for key in pairs(p.directory().pages) do p.learnset(key) end
    return sets
end

local metaFields={['日期']='date',['名称']='label',['赛季']='season',['显示日期']='display_date',
                  ['显示名称']='display_name',['显示赛季']='display_season'}
local changeGroups={['技能']='skill',['学习关系']='learnset',['种族值']='stats',['形态资料']='identity',
    ['特性']='feature',['蛋组']='breeding',['进化']='evolution',['首领']='lord',['图鉴手册']='handbook'}
local actions={['新增']='added',['移除']='removed',['登场']='introduced',['新增首领']='lord_added'}
local changeFields={['字段']='field',['名称']='name',['学习方式']='source',['条件']='qualifier',['内容']='value'}
local function change(r)
    local c={group=assert(changeGroups[r['分类']]),action=actions[r['操作']],delta=tonumber(r['差值'])}
    for label,key in pairs(changeFields) do c[key]=r[label] end
    for label,key in pairs({['更新前']='before',['更新后']='after'}) do
        if r[label..'项目'] then
            c[key]={};for v in names(r[label..'项目']) do table.insert(c[key],trim(v)) end
        else c[key]=tonumber(r[label..'数值']) or r[label..'文本'] end
    end
    return c
end
local history
function p.history()
    if history then return history end
    local result={versions={},pets={}}
    for tag,params in records(read('模板:图鉴版本目录')) do
        if tag=='图鉴版本登记' then
            local version=fields(params)['版本键']
            local events,introduced={},{}
            for row,values in records(read('模板:图鉴版本/'..version,true)) do
                if row=='图鉴历史版本' then
                    local r=fields(values)
                    assert(r['版本键']==version,'历史版本键不符：'..version)
                    local meta={}
                    for label,key in pairs(metaFields) do meta[key]=r[label] end
                    result.versions[version]=meta
                    for name in names(r['登场形态']) do introduced[trim(name)]=true end
                elseif row=='图鉴历史变动' then
                    local r=fields(values);local c=change(r)
                    for name in names(r['适用形态']) do
                        name=trim(name)
                        events[name]=events[name] or {};table.insert(events[name],c)
                    end
                end
            end
            for name,changes in pairs(events) do
                local key=p.key('pet',name)
                if key and result.versions[version] then
                    result.pets[key]=result.pets[key] or {}
                    table.insert(result.pets[key],{version=version,changes=changes,kind=introduced[name] and 'introduced' or 'changed'})
                end
            end
        end
    end
    for _,events in pairs(result.pets) do
        table.sort(events,function(a,b)
            local x,y=result.versions[a.version].date,result.versions[b.version].date
            if x==y then return a.version<b.version end
            return x<y
        end)
    end
    history=result
    return result
end
local function invocation(title, tag)
    for name,parameters in records(read(title)) do
        if name==tag then return fields(parameters) end
    end
    error('资料页缺少模板「'..tag..'」：'..title)
end

local function project(r,mapping)
    local out={}
    for name,key in pairs(mapping) do
        if r[name] and r[name]~='' then out[key]=r[name] end
    end
    return out
end
local function effectRows(source)
    local rows={}
    for name,parameters in records(source) do
        if name=='图鉴机制行' then
            local r=fields(parameters)
            local row=project(r,{['名称']='label',['图标']='icon',['备注']='note'})
            row.bar=tonumber(r['比例'])
            row.effects={}
            for child,item in records(r['效果'] or '') do
                if child=='图鉴机制效果' then
                    table.insert(row.effects,project(fields(item),{['目标']='target',['项目']='label',['数值']='value'}))
                end
            end
            table.insert(rows,row)
        end
    end
    return rows
end
local function mechanism(title)
    local r=invocation(title,'图鉴机制表')
    if r['启用']=='否' then return nil end
    local out=project(r,{['标题']='title',['说明']='intro',['备注']='note',['图标']='icon'})
    if r['类型']=='档位' then out.kind='tiers' end
    out.rows=effectRows(r['条目'] or '')
    if r['附表条目'] then
        out.extra={rows=effectRows(r['附表条目']),title=r['附表标题'],note=r['附表备注']}
    end
    if r['列1'] then
        out.columns={}
        while r['列'..(#out.columns+1)] do table.insert(out.columns,r['列'..(#out.columns+1)]) end
    end
    return out
end
local terms, bans
function p.terms()
    if terms then return terms end
    terms={}
    for r in p.rows(read('模板:图鉴战斗术语'),'图鉴术语行') do
        local row={note=r['名称'],desc=r['说明']}
        for key in names(r['编号']) do
            key=trim(key)
            terms[tonumber(key) or key]=row
        end
    end
    return terms
end
function p.bans()
    if bans then return bans end
    bans={by_pet={},by_skill={}}
    for r in p.rows(read('模板:图鉴排位限制'),'图鉴排位限制行') do
        local skill=p.key('skill',r['技能'] or '')
        if skill then
            local pets={}
            for name in names(r['受限形态']) do
                local pet=p.key('pet',name)
                if pet then
                    table.insert(pets,pet)
                    bans.by_pet[pet]=bans.by_pet[pet] or {}
                    table.insert(bans.by_pet[pet],skill)
                end
            end
            bans.by_skill[skill]=pets
        end
    end
    for _,skills in pairs(bans.by_pet) do table.sort(skills) end
    return bans
end
local filters
function p.filters()
    if filters then return filters end
    local r=invocation('模板:图鉴筛选设置','图鉴筛选资料')
    filters={season_order={},season_names={},tag_order={}}
    for spec in names(r['赛季']) do
        local key,label=spec:match('^%s*(S%d+)%s*=%s*(.-)%s*$')
        if key then table.insert(filters.season_order,key);filters.season_names[key]=label end
    end
    for tag in names(r['技能标签']) do table.insert(filters.tag_order,trim(tag)) end
    return filters
end
local registered, byKey, definitions
function p.registration()
    if registered then return registered end
    registered,byKey,definitions={},{},{}
    for tag,parameters in records(read('模板:图鉴资料目录')) do
        if tag=='图鉴登记项' then
            local r=fields(parameters)
            local item={title=r['条目'],key=r['图鉴键'],game=tonumber(r['游戏编号']),
                trait=r['特性页ID']~=nil,mechanism=r['机制页ID']~=nil}
            registered[item.title]=item
            byKey[item.key]=item
        end
    end
    return registered
end
function p.definition(key)
    p.registration()
    local item=byKey[key]
    if not item then return nil end
    if not definitions[key] then
        local r=invocation(item.title,item.trait and '特性' or '技能')
        r['页面标题'],r['游戏编号']=item.title,item.game
        if item.mechanism then
            local title='模板:图鉴机制/'..item.title
            r['详细效果']=mechanism(title)
            if r['详细效果'] then r['机制资料页']=title end
        end
        definitions[key]=r
    end
    return definitions[key]
end
return p