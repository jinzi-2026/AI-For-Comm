# 平台功能类 / 智能体管理 / SKILL HUB

> 共 10 个接口。来源：百炼专属版 OpenTrek API 文档中心。

---

# 安装已分享的Skill

- **分类路径**: 平台功能类 / 智能体管理 / SKILL HUB
- **API Code**: agent.api.skill.installshared
- **唯一编码**: sfm.api.openapi-agent.agent.api.skill.installshared
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:30226/gatectl/agent/api/skill/installShared

## 接口说明

将已分享的Skill安装到当前工作空间。可以通过查看请求示例，点击 curl 命令示例右侧的调试按钮验证业务接口调用效果。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| x-sfm-workspacecode | 目标工作空间 | String | 是 | your_workspace_code |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| skillCode | Skill唯一标识 | String | 是 | sk-abc123 |

## 响应参数

### 请求参数
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | Boolean | 是 | true |
| data | 安装后的Skill数据 | Object | 是 | {} |
| errorCode | 错误码 | String | 是 |  |
| errorMsg | 错误描述 | String | 是 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' 'http://10.128.203.200:30226/gatectl/agent/api/skill/installShared' \
-H 'Content-Type: application/json' \
-H 'x-sfm-workspacecode: xxx' \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-d '{"skillCode": "sk-abc123"}'
```

## 响应示例

### 返回数据
```
{"errorMessages":[],"success":true,"data":{"id":142,"skillCode":"cf5241ac-911f-4c14-b74d-eab4e04d8351","skillVersion":"1780920773649","skillAlias":"my-scan-skill","name":"skill-vetter","description":"Security-first skill vetting for AI agents. Use before installing any skill from ClawdHub, GitHub, or other sources. Checks for red flags, permission scope, and suspicious patterns.","skillType":"FILE","zipUrl":null,"skillRefs":null,"skillMd":"---\nname: skill-vetter\nversion: 1.0.0\ndescription: Security-first skill vetting for AI agents. Use before installing any skill from ClawdHub, GitHub, or other sources. Checks for red flags, permission scope, and suspicious patterns.\n---\n\n# Skill Vetter \uD83D\uDD12\n\nSecurity-first vetting protocol for AI agent skills. **Never install a skill without vetting it first.**\n\n## When to Use\n\n- Before installing any skill from ClawdHub\n- Before running skills from GitHub repos\n- When evaluating skills shared by other agents\n- Anytime you're asked to install unknown code\n\n## Vetting Protocol\n\n### Step 1: Source Check\n\n```\nQuestions to answer:\n- [ ] Where did this skill come from?\n- [ ] Is the author known/reputable?\n- [ ] How many downloads/stars does it have?\n- [ ] When was it last updated?\n- [ ] Are there reviews from other agents?\n```\n\n### Step 2: Code Review (MANDATORY)\n\nRead ALL files in the skill. Check for these **RED FLAGS**:\n\n```\n\uD83D\uDEA8 REJECT IMMEDIATELY IF YOU SEE:\n─────────────────────────────────────────\n• curl/wget to unknown URLs\n• Sends data to external servers\n• Requests credentials/tokens/API keys\n• Reads ~/.ssh, ~/.aws, ~/.config without clear reason\n• Accesses MEMORY.md, USER.md, SOUL.md, IDENTITY.md\n• Uses base64 decode on anything\n• Uses eval() or exec() with external input\n• Modifies system files outside workspace\n• Installs packages without listing them\n• Network calls to IPs instead of domains\n• Obfuscated code (compressed, encoded, minified)\n• Requests elevated/sudo permissions\n• Accesses browser cookies/sessions\n• Touches credential files\n─────────────────────────────────────────\n```\n\n### Step 3: Permission Scope\n\n```\nEvaluate:\n- [ ] What files does it need to read?\n- [ ] What files does it need to write?\n- [ ] What commands does it run?\n- [ ] Does it need network access? To where?\n- [ ] Is the scope minimal for its stated purpose?\n```\n\n### Step 4: Risk Classification\n\n| Risk Level | Examples | Action |\n|------------|----------|--------|\n| \uD83D\uDFE2 LOW | Notes, weather, formatting | Basic review, install OK |\n| \uD83D\uDFE1 MEDIUM | File ops, browser, APIs | Full code review required |\n| \uD83D\uDD34 HIGH | Credentials, trading, system | Human approval required |\n| ⛔ EXTREME | Security configs, root access | Do NOT install |\n\n## Output Format\n\nAfter vetting, produce this report:\n\n```\nSKILL VETTING REPORT\n═══════════════════════════════════════\nSkill: [name]\nSource: [ClawdHub / GitHub / other]\nAuthor: [username]\nVersion: [version]\n───────────────────────────────────────\nMETRICS:\n• Downloads/Stars: [count]\n• Last Updated: [date]\n• Files Reviewed: [count]\n───────────────────────────────────────\nRED FLAGS: [None / List them]\n\nPERMISSIONS NEEDED:\n• Files: [list or \"None\"]\n• Network: [list or \"None\"]  \n• Commands: [list or \"None\"]\n───────────────────────────────────────\nRISK LEVEL: [\uD83D\uDFE2 LOW / \uD83D\uDFE1 MEDIUM / \uD83D\uDD34 HIGH / ⛔ EXTREME]\n\nVERDICT: [✅ SAFE TO INSTALL / ⚠️ INSTALL WITH CAUTION / ❌ DO NOT INSTALL]\n\nNOTES: [Any observations]\n═══════════════════════════════════════\n```\n\n## Quick Vet Commands\n\nFor GitHub-hosted skills:\n```bash\n# Check repo stats\ncurl -s \"https://api.github.com/repos/OWNER/REPO\" | jq '{stars: .stargazers_count, forks: .forks_count, updated: .updated_at}'\n\n# List skill files\ncurl -s \"https://api.github.com/repos/OWNER/REPO/contents/skills/SKILL_NAME\" | jq '.[].name'\n\n# Fetch and review SKILL.md\ncurl -s \"https://raw.githubusercontent.com/OWNER/REPO/main/skills/SKILL_NAME/SKILL.md\"\n```\n\n## Trust Hierarchy\n\n1. **Official OpenClaw skills** → Lower scrutiny (still review)\n2. **High-star repos (1000+)** → Moderate scrutiny\n3. **Known authors** → Moderate scrutiny\n4. **New/unknown sources** → Maximum scrutiny\n5. **Skills requesting credentials** → Human approval always\n\n## Remember\n\n- No skill is worth compromising security\n- When in doubt, don't install\n- Ask your human for high-risk decisions\n- Document what you vet for future reference\n\n---\n\n*Paranoia is a feature.* \uD83D\uDD12\uD83E\uDD80\n","scanReport":{"filePath":"http://sfm-lite-0518.oss-cn-hangzhou.aliyuncs.com/agent/skill-files/bc0d15d1-7374-4a49-badd-4bf50476dfba/skill-vetter.zip?Expires=1780921566&OSSAccessKeyId=LTAI5tNW8bc4zmAkqZLzNvcB&Signature=ik5oeP3Ae%2BX8yX5aKa3TcwT2%2Ba4%3D","securityStatus":true,"insecurityReasons":[]},"status":"PUBLISHED","masterFlag":true,"labels":null,"feature":{"share":{"sourceSkillCode":"d001c015-9008-456b-8f0b-28562902df11","sourceSkillVersion":"1780918391717","sourceSkillCategory":"share"}},"shareWorkspaces":null,"workspaceCode":"84e47d28-0570-4469-b729-de76d89362f0","tenant":"baseline","gmtCreate":"2026-06-08T12:12:53.649+00:00","gmtModified":"2026-06-08T12:12:53.649+00:00","creator":{"id":null,"gmtCreate":null,"gmtModified":null,"tenant":null,"uniqueCode":"7551a976815b413bb859074c9b0677d7","source":null,"outerId":null,"name":"opentrek"},"modifier":{"id":null,"gmtCreate":null,"gmtModified":null,"tenant":null,"uniqueCode":"7551a976815b413bb859074c9b0677d7","source":null,"outerId":null,"name":"opentrek"},"skillCategory":"workspace","installStatus":null,"exampleQuestions":null,"newVersionFlag":null},"errorCode":null,"errorMsg":null,"extraData":null,"traceId":null,"env":null,"other":null,"errorMessage":null,"firstErrorMessage":null,"failure":false}
```

## 状态码说明

### 网关异常状态码说明
| Http状态码 | 错误描述 | 错误释义 |
| --- | --- | --- |
| 401 | GATEWAY APP_KEY MISSING! | 网关必填参数缺失 |
| 401 | GATEWAY APP_KEY WRONG! | 鉴权失败,无效 APP_KEY |
| 401 | GATEWAY APP_KEY ALREADY EXPIRED! | 鉴权失败,APP_KEY 已过期 |
| 401 | GATEWAY ROLE NOT MATCH! | 鉴权失败,当前 APP_KEY 归属用户对应的角色不匹配 |
| 401 | GATEWAY ROLE HAS EXPIRED! | 鉴权失败,当前 APP_KEY 归属用户对应的角色已过期 |
| 403 | GATEWAY APP_PATH NOT FOUND! | 无效的服务调用路径 |
| 403 | GATEWAY APP_PATH NOT REGISTER! | 当前服务调用路径未注册 |
| 429 | GATEWAY LIMIT ! | 服务触发限流,请稍后再试 |
| 429 | GATEWAY LIMIT CURRENT CALL TYPE ! | 服务触发限流,请稍后再试 |
| 403 | GATEWAY HEADER PARAMETER MISSING! | 业务所需必填参数缺失 |
| 403 | GATEWAY PARAMETER WORKSPACE NO MATCH! | 传递的工作空间编码与APP_KEY归属用户关联的工作空间编码不匹配 |
| 401 | GATEWAY AUTH_TYPE WRONG! | 鉴权失败,不支持的鉴权方式 |
| 401 | GATEWAY AUTH_USER NOT MATCH WRONG! | 鉴权失败,AK用户信息不匹配 |
| 401 | GATEWAY AUTH_USER_ROLE WRONG! | 鉴权失败,用户角色不匹配 |


---

# 查询Skill版本列表

- **分类路径**: 平台功能类 / 智能体管理 / SKILL HUB
- **API Code**: agent.api.skill.listversions
- **唯一编码**: sfm.api.openapi-agent.agent.api.skill.listversions
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:30226/gatectl/agent/api/skill/listVersions

## 接口说明

查询指定Skill的所有版本列表。可以通过查看请求示例，点击 curl 命令示例右侧的调试按钮验证业务接口调用效果。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| x-sfm-workspacecode | 目标工作空间 | String | 是 | your_workspace_code |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| skillCode | Skill唯一标识 | String | 是 | c32e0b39-dfbe-45d7-89b2-23226465a12a |

## 响应参数

### 请求参数
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | Boolean | 是 | true |
| data | Skill版本列表 | List<Object> | 是 | [] |
| errorCode | 错误码 | String | 是 |  |
| errorMsg | 错误描述 | String | 是 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' 'http://10.128.203.200:30226/gatectl/agent/api/skill/listVersions' \
-H 'Content-Type: application/json' \
-H 'x-sfm-workspacecode: xxx' \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-d '{"skillCode": "sk-abc123"}'
```

## 响应示例

### 返回数据
```
{"errorMessages":[],"success":true,"data":[{"id":105,"skillCode":"c32e0b39-dfbe-45d7-89b2-23226465a12a","skillVersion":"1780888817410","skillAlias":"asdf","name":"amap","description":"使用高德地图Web服务API进行地点搜索、天气查询和路线规划。","skillType":"FILE","zipUrl":null,"skillRefs":null,"skillMd":"---\nname: amap\ndescription: 使用高德地图Web服务API进行地点搜索、天气查询和路线规划。\nhomepage: https://lbs.amap.com/\nmetadata: {\"clawdbot\":{\"emoji\":\"\uD83D\uDDFA️\",\"requires\":{\"bins\":[\"curl\"]},\"primaryEnv\":\"AMAP_KEY\"}}\n---\n\n# 高德地图 (Amap)\n\n本技能使用高德地图 Web 服务 API 提供丰富的地理位置服务。\n\n**重要：** 使用本技能前，你必须在高德开放平台申请一个 Web 服务 API Key，并将其设置为环境变量 `AMAP_KEY`。\n\n```bash\nexport AMAP_KEY=\"你的Web服务API Key\"\n```\n\nClawdbot 会自动读取这个环境变量来调用 API。\n\n## 何时使用 (触发条件)\n\n当用户提出以下类型的请求时，应优先使用本技能：\n- \"帮我查一下[城市]的天气\"\n- \"搜索[地点]附近的[东西]\"\n- \"查找[关键词]的位置\"\n- \"从[A]到[B]怎么走？\"\n- \"查询[地址]的经纬度\"\n- \"这个坐标[经度,纬度]是哪里？\"\n\n## 核心功能与用法\n\n### 1. 天气查询\n\n用于查询指定城市的实时天气或天气预报。\n\n**注意：** API 需要城市的 `adcode`。如果不知道 adcode，可以先通过 **行政区划查询** 功能获取。\n\n#### 查询实时天气\n```bash\n# 将 [城市adcode] 替换为实际的行政区编码, 例如北京是 110000\ncurl \"https://restapi.amap.com/v3/weather/weatherInfo?key=$AMAP_KEY&city=[城市adcode]&extensions=base\"\n```\n\n#### 查询天气预报\n```bash\n# 将 [城市adcode] 替换为实际的行政区编码\ncurl \"https://restapi.amap.com/v3/weather/weatherInfo?key=$AMAP_KEY&city=[城市adcode]&extensions=all\"\n```\n\n### 2. 地点搜索 (POI)\n\n用于根据关键字在指定城市搜索地点信息。\n\n```bash\n# 将 [关键词] 和 [城市] 替换为用户提供的内容\ncurl \"https://restapi.amap.com/v3/place/text?key=$AMAP_KEY&keywords=[关键词]&city=[城市]\"\n```\n\n### 3. 驾车路径规划\n\n用于规划两个地点之间的驾车路线。\n\n**注意：** API 需要起终点的经纬度坐标。如果用户提供的是地址，需要先通过 **地理编码** 功能将地址转换为坐标。\n\n```bash\n# 将 [起点经纬度] 和 [终点经纬度] 替换为实际坐标，格式为 \"经度,纬度\"\ncurl \"https://restapi.amap.com/v3/direction/driving?key=$AMAP_KEY&origin=[起点经纬度]&destination=[终点经纬度]\"\n```\n\n### 4. 地理编码 (地址 → 坐标)\n\n将结构化的地址信息转换为经纬度坐标。\n\n```bash\n# 将 [地址] 替换为用户提供的地址\ncurl \"https://restapi.amap.com/v3/geocode/geo?key=$AMAP_KEY&address=[地址]\"\n```\n\n### 5. 逆地理编码 (坐标 → 地址)\n\n将经纬度坐标转换为结构化的地址信息。\n\n```bash\n# 将 [经纬度] 替换为实际坐标，格式为 \"经度,纬度\"\ncurl \"https://restapi.amap.com/v3/geocode/regeo?key=$AMAP_KEY&location=[经纬度]\"\n```\n\n### 6. 行政区划查询 (获取 adcode)\n\n用于查询省、市、区、街道的行政区划信息，包括 `adcode` 和边界。\n\n```bash\n# 将 [关键词] 替换为城市或区域名称，例如 \"北京市\"\ncurl \"https://restapi.amap.com/v3/config/district?key=$AMAP_KEY&keywords=[关键词]&subdistrict=0\"\n```\n","scanReport":{"filePath":"agent/skill-files/8efb8fba-bb3b-4631-ae95-d89000ca0a8d/amap.zip","securityStatus":true,"insecurityReasons":[]},"status":"PUBLISHED","masterFlag":true,"labels":null,"feature":{"exampleQuestions":["如何查询商务出差目的地的实时天气？","怎样快速搜索公司周边的商务接待餐厅？","如何规划办公地到供应商工厂的最优路线？"]},"shareWorkspaces":["84e47d28-0570-4469-b729-de76d89362f0"],"workspaceCode":"7a92789c-3882-43f5-be70-87c84b7fbede","tenant":"baseline","gmtCreate":"2026-06-08T03:20:17.410+00:00","gmtModified":"2026-06-08T03:20:17.410+00:00","creator":{"id":null,"gmtCreate":null,"gmtModified":null,"tenant":null,"uniqueCode":"7551a976815b413bb859074c9b0677d7","source":null,"outerId":null,"name":"opentrek"},"modifier":{"id":null,"gmtCreate":null,"gmtModified":null,"tenant":null,"uniqueCode":"4e01afc2494d40d7aff9145504a36a14","source":null,"outerId":null,"name":"长堤"},"skillCategory":"workspace","installStatus":null,"exampleQuestions":null,"newVersionFlag":null},{"id":93,"skillCode":"c32e0b39-dfbe-45d7-89b2-23226465a12a","skillVersion":"1780556028331","skillAlias":"asdf","name":"amap","description":"使用高德地图Web服务API进行地点搜索、天气查询和路线规划。","skillType":"FILE","zipUrl":null,"skillRefs":null,"skillMd":"---\nname: amap\ndescription: 使用高德地图Web服务API进行地点搜索、天气查询和路线规划。\nhomepage: https://lbs.amap.com/\nmetadata: {\"clawdbot\":{\"emoji\":\"\uD83D\uDDFA️\",\"requires\":{\"bins\":[\"curl\"]},\"primaryEnv\":\"AMAP_KEY\"}}\n---\n\n# 高德地图 (Amap)\n\n本技能使用高德地图 Web 服务 API 提供丰富的地理位置服务。\n\n**重要：** 使用本技能前，你必须在高德开放平台申请一个 Web 服务 API Key，并将其设置为环境变量 `AMAP_KEY`。\n\n```bash\nexport AMAP_KEY=\"你的Web服务API Key\"\n```\n\nClawdbot 会自动读取这个环境变量来调用 API。\n\n## 何时使用 (触发条件)\n\n当用户提出以下类型的请求时，应优先使用本技能：\n- \"帮我查一下[城市]的天气\"\n- \"搜索[地点]附近的[东西]\"\n- \"查找[关键词]的位置\"\n- \"从[A]到[B]怎么走？\"\n- \"查询[地址]的经纬度\"\n- \"这个坐标[经度,纬度]是哪里？\"\n\n## 核心功能与用法\n\n### 1. 天气查询\n\n用于查询指定城市的实时天气或天气预报。\n\n**注意：** API 需要城市的 `adcode`。如果不知道 adcode，可以先通过 **行政区划查询** 功能获取。\n\n#### 查询实时天气\n```bash\n# 将 [城市adcode] 替换为实际的行政区编码, 例如北京是 110000\ncurl \"https://restapi.amap.com/v3/weather/weatherInfo?key=$AMAP_KEY&city=[城市adcode]&extensions=base\"\n```\n\n#### 查询天气预报\n```bash\n# 将 [城市adcode] 替换为实际的行政区编码\ncurl \"https://restapi.amap.com/v3/weather/weatherInfo?key=$AMAP_KEY&city=[城市adcode]&extensions=all\"\n```\n\n### 2. 地点搜索 (POI)\n\n用于根据关键字在指定城市搜索地点信息。\n\n```bash\n# 将 [关键词] 和 [城市] 替换为用户提供的内容\ncurl \"https://restapi.amap.com/v3/place/text?key=$AMAP_KEY&keywords=[关键词]&city=[城市]\"\n```\n\n### 3. 驾车路径规划\n\n用于规划两个地点之间的驾车路线。\n\n**注意：** API 需要起终点的经纬度坐标。如果用户提供的是地址，需要先通过 **地理编码** 功能将地址转换为坐标。\n\n```bash\n# 将 [起点经纬度] 和 [终点经纬度] 替换为实际坐标，格式为 \"经度,纬度\"\ncurl \"https://restapi.amap.com/v3/direction/driving?key=$AMAP_KEY&origin=[起点经纬度]&destination=[终点经纬度]\"\n```\n\n### 4. 地理编码 (地址 → 坐标)\n\n将结构化的地址信息转换为经纬度坐标。\n\n```bash\n# 将 [地址] 替换为用户提供的地址\ncurl \"https://restapi.amap.com/v3/geocode/geo?key=$AMAP_KEY&address=[地址]\"\n```\n\n### 5. 逆地理编码 (坐标 → 地址)\n\n将经纬度坐标转换为结构化的地址信息。\n\n```bash\n# 将 [经纬度] 替换为实际坐标，格式为 \"经度,纬度\"\ncurl \"https://restapi.amap.com/v3/geocode/regeo?key=$AMAP_KEY&location=[经纬度]\"\n```\n\n### 6. 行政区划查询 (获取 adcode)\n\n用于查询省、市、区、街道的行政区划信息，包括 `adcode` 和边界。\n\n```bash\n# 将 [关键词] 替换为城市或区域名称，例如 \"北京市\"\ncurl \"https://restapi.amap.com/v3/config/district?key=$AMAP_KEY&keywords=[关键词]&subdistrict=0\"\n```\n","scanReport":{"filePath":"agent/skill-files/42e8ed34-6580-4217-ab41-ddf8428f06a1/amap.zip","securityStatus":true,"insecurityReasons":[]},"status":"PUBLISHED","masterFlag":false,"labels":null,"feature":{"exampleQuestions":["如何查询商务出差目的地的实时天气？","怎样快速搜索公司周边的商务接待餐厅？","如何规划办公地到供应商工厂的最优路线？"],"agentRelations":[]},"shareWorkspaces":["84e47d28-0570-4469-b729-de76d89362f0"],"workspaceCode":"7a92789c-3882-43f5-be70-87c84b7fbede","tenant":"baseline","gmtCreate":"2026-06-04T06:53:48.331+00:00","gmtModified":"2026-06-08T03:20:17.408+00:00","creator":{"id":null,"gmtCreate":null,"gmtModified":null,"tenant":null,"uniqueCode":"7551a976815b413bb859074c9b0677d7","source":null,"outerId":null,"name":"opentrek"},"modifier":{"id":null,"gmtCreate":null,"gmtModified":null,"tenant":null,"uniqueCode":"4e01afc2494d40d7aff9145504a36a14","source":null,"outerId":null,"name":"长堤"},"skillCategory":"workspace","installStatus":null,"exampleQuestions":null,"newVersionFlag":null},{"id":92,"skillCode":"c32e0b39-dfbe-45d7-89b2-23226465a12a","skillVersion":"1780555679274","skillAlias":"asdf","name":"amap","description":"使用高德地图Web服务API进行地点搜索、天气查询和路线规划。","skillType":"FILE","zipUrl":null,"skillRefs":null,"skillMd":"---\nname: amap\ndescription: 使用高德地图Web服务API进行地点搜索、天气查询和路线规划。\nhomepage: https://lbs.amap.com/\nmetadata: {\"clawdbot\":{\"emoji\":\"\uD83D\uDDFA️\",\"requires\":{\"bins\":[\"curl\"]},\"primaryEnv\":\"AMAP_KEY\"}}\n---\n\n# 高德地图 (Amap)\n\n本技能使用高德地图 Web 服务 API 提供丰富的地理位置服务。\n\n**重要：** 使用本技能前，你必须在高德开放平台申请一个 Web 服务 API Key，并将其设置为环境变量 `AMAP_KEY`。\n\n```bash\nexport AMAP_KEY=\"你的Web服务API Key\"\n```\n\nClawdbot 会自动读取这个环境变量来调用 API。\n\n## 何时使用 (触发条件)\n\n当用户提出以下类型的请求时，应优先使用本技能：\n- \"帮我查一下[城市]的天气\"\n- \"搜索[地点]附近的[东西]\"\n- \"查找[关键词]的位置\"\n- \"从[A]到[B]怎么走？\"\n- \"查询[地址]的经纬度\"\n- \"这个坐标[经度,纬度]是哪里？\"\n\n## 核心功能与用法\n\n### 1. 天气查询\n\n用于查询指定城市的实时天气或天气预报。\n\n**注意：** API 需要城市的 `adcode`。如果不知道 adcode，可以先通过 **行政区划查询** 功能获取。\n\n#### 查询实时天气\n```bash\n# 将 [城市adcode] 替换为实际的行政区编码, 例如北京是 110000\ncurl \"https://restapi.amap.com/v3/weather/weatherInfo?key=$AMAP_KEY&city=[城市adcode]&extensions=base\"\n```\n\n#### 查询天气预报\n```bash\n# 将 [城市adcode] 替换为实际的行政区编码\ncurl \"https://restapi.amap.com/v3/weather/weatherInfo?key=$AMAP_KEY&city=[城市adcode]&extensions=all\"\n```\n\n### 2. 地点搜索 (POI)\n\n用于根据关键字在指定城市搜索地点信息。\n\n```bash\n# 将 [关键词] 和 [城市] 替换为用户提供的内容\ncurl \"https://restapi.amap.com/v3/place/text?key=$AMAP_KEY&keywords=[关键词]&city=[城市]\"\n```\n\n### 3. 驾车路径规划\n\n用于规划两个地点之间的驾车路线。\n\n**注意：** API 需要起终点的经纬度坐标。如果用户提供的是地址，需要先通过 **地理编码** 功能将地址转换为坐标。\n\n```bash\n# 将 [起点经纬度] 和 [终点经纬度] 替换为实际坐标，格式为 \"经度,纬度\"\ncurl \"https://restapi.amap.com/v3/direction/driving?key=$AMAP_KEY&origin=[起点经纬度]&destination=[终点经纬度]\"\n```\n\n### 4. 地理编码 (地址 → 坐标)\n\n将结构化的地址信息转换为经纬度坐标。\n\n```bash\n# 将 [地址] 替换为用户提供的地址\ncurl \"https://restapi.amap.com/v3/geocode/geo?key=$AMAP_KEY&address=[地址]\"\n```\n\n### 5. 逆地理编码 (坐标 → 地址)\n\n将经纬度坐标转换为结构化的地址信息。\n\n```bash\n# 将 [经纬度] 替换为实际坐标，格式为 \"经度,纬度\"\ncurl \"https://restapi.amap.com/v3/geocode/regeo?key=$AMAP_KEY&location=[经纬度]\"\n```\n\n### 6. 行政区划查询 (获取 adcode)\n\n用于查询省、市、区、街道的行政区划信息，包括 `adcode` 和边界。\n\n```bash\n# 将 [关键词] 替换为城市或区域名称，例如 \"北京市\"\ncurl \"https://restapi.amap.com/v3/config/district?key=$AMAP_KEY&keywords=[关键词]&subdistrict=0\"\n```\n","scanReport":{"filePath":"agent/skill-files/70083831-e2db-46f0-9199-ddd5b4e85d72/amap.zip","securityStatus":true,"insecurityReasons":[]},"status":"PUBLISHED","masterFlag":false,"labels":null,"feature":{"exampleQuestions":["如何查询商务出差目的地的实时天气？","怎样快速搜索公司周边的商务接待餐厅？","如何规划办公地到供应商工厂的最优路线？"],"agentRelations":[{"agentCode":"f53cca02-cc33-48d8-857f-26da7f86b6d1","agentVersion":"1780555943159"},{"agentCode":"8fa53e58-0a1f-4e63-b24f-c6e894317234","agentVersion":"1780555847293"},{"agentCode":"8fa53e58-0a1f-4e63-b24f-c6e894317234","agentVersion":"1780555901813"}]},"shareWorkspaces":null,"workspaceCode":"7a92789c-3882-43f5-be70-87c84b7fbede","tenant":"baseline","gmtCreate":"2026-06-04T06:47:59.276+00:00","gmtModified":"2026-06-08T02:27:01.925+00:00","creator":{"id":null,"gmtCreate":null,"gmtModified":null,"tenant":null,"uniqueCode":"7551a976815b413bb859074c9b0677d7","source":null,"outerId":null,"name":"opentrek"},"modifier":{"id":null,"gmtCreate":null,"gmtModified":null,"tenant":null,"uniqueCode":"7551a976815b413bb859074c9b0677d7","source":null,"outerId":null,"name":"opentrek"},"skillCategory":"workspace","installStatus":null,"exampleQuestions":null,"newVersionFlag":null}],"errorCode":null,"errorMsg":null,"extraData":null,"traceId":null,"env":null,"other":null,"errorMessage":null,"firstErrorMessage":null,"failure":false}
```

## 状态码说明

### 网关异常状态码说明
| Http状态码 | 错误描述 | 错误释义 |
| --- | --- | --- |
| 401 | GATEWAY APP_KEY MISSING! | 网关必填参数缺失 |
| 401 | GATEWAY APP_KEY WRONG! | 鉴权失败,无效 APP_KEY |
| 401 | GATEWAY APP_KEY ALREADY EXPIRED! | 鉴权失败,APP_KEY 已过期 |
| 401 | GATEWAY ROLE NOT MATCH! | 鉴权失败,当前 APP_KEY 归属用户对应的角色不匹配 |
| 401 | GATEWAY ROLE HAS EXPIRED! | 鉴权失败,当前 APP_KEY 归属用户对应的角色已过期 |
| 403 | GATEWAY APP_PATH NOT FOUND! | 无效的服务调用路径 |
| 403 | GATEWAY APP_PATH NOT REGISTER! | 当前服务调用路径未注册 |
| 429 | GATEWAY LIMIT ! | 服务触发限流,请稍后再试 |
| 429 | GATEWAY LIMIT CURRENT CALL TYPE ! | 服务触发限流,请稍后再试 |
| 403 | GATEWAY HEADER PARAMETER MISSING! | 业务所需必填参数缺失 |
| 403 | GATEWAY PARAMETER WORKSPACE NO MATCH! | 传递的工作空间编码与APP_KEY归属用户关联的工作空间编码不匹配 |
| 401 | GATEWAY AUTH_TYPE WRONG! | 鉴权失败,不支持的鉴权方式 |
| 401 | GATEWAY AUTH_USER NOT MATCH WRONG! | 鉴权失败,AK用户信息不匹配 |
| 401 | GATEWAY AUTH_USER_ROLE WRONG! | 鉴权失败,用户角色不匹配 |


---

# 查询Skill列表

- **分类路径**: 平台功能类 / 智能体管理 / SKILL HUB
- **API Code**: agent.api.skill.querypage
- **唯一编码**: sfm.api.openapi-agent.agent.api.skill.querypage
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:30226/gatectl/agent/api/skill/queryPage

## 接口说明

分页查询空间Skill列表。可以通过查看请求示例，点击 curl 命令示例右侧的调试按钮验证业务接口调用效果。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| x-sfm-workspacecode | 目标工作空间 | String | 是 | your_workspace_code |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| current | 当前页数 | Integer | 是 | 1 |
| pageSize | 每页条数 | Integer | 是 | 10 |
| skillCategory | Skill分类，workspace=空间级，platform=平台级，share=共享 | String | 否 | workspace |
| skillType | Skill类型，FILE/TOOL/WORKFLOW | String | 否 | FILE |
| keyword | 搜索关键词，匹配名称或别名 | String | 否 |  |
| skillCode | Skill唯一标识 | String | 否 |  |

## 响应参数

### 请求参数
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | Boolean | 是 | true |
| data | 返回数据 | Object | 是 | {} |
| data.total | 查询到的Skill总数 | Integer | 是 | 1 |
| data.list | 查询到的Skill列表 | List<Object> | 是 |  |
| data.list.skillCode | Skill唯一标识 | String | 是 | sk-abc123 |
| data.list.name | Skill名称 | String | 是 | 数据分析Skill |
| data.list.skillAlias | Skill别名 | String | 是 | data-analysis |
| data.list.skillType | Skill类型 | String | 是 | FILE |
| data.list.skillCategory | Skill分类 | String | 是 | workspace |
| data.list.version | Skill版本 | String | 是 | 1716800000000 |
| data.list.workspaceCode | 所属工作空间编码 | String | 是 | baseline |
| data.list.gmtCreate | 创建时间 | String | 是 | 2025-08-29T11:43:54.722+00:00 |
| data.list.gmtModified | 修改时间 | String | 是 | 2025-08-29T11:43:54.722+00:00 |
| data.pageSize | 每页大小 | Integer | 是 | 10 |
| data.current | 目前所在页数 | Integer | 是 | 1 |
| errorCode | 错误码 | String | 是 |  |
| errorMsg | 错误描述 | String | 是 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' 'http://10.128.203.200:30226/gatectl/agent/api/skill/queryPage' \
-H 'Content-Type: application/json' \
-H 'x-sfm-workspacecode: xxx' \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-d '{"current": 1,"pageSize": 10,"skillCategory": "workspace","skillType": "FILE"}'
```

## 响应示例

### 返回数据
```
{"errorMessages":[],"success":true,"data":{"extInfos":{},"total":1,"list":[{"id":105,"skillCode":"c32e0b39-dfbe-45d7-89b2-23226465a12a","skillVersion":"1780888817410","skillAlias":"asdf","name":"amap","description":"使用高德地图Web服务API进行地点搜索、天气查询和路线规划。","skillType":"FILE","zipUrl":null,"skillRefs":null,"skillMd":"---\nname: amap\ndescription: 使用高德地图Web服务API进行地点搜索、天气查询和路线规划。\nhomepage: https://lbs.amap.com/\nmetadata: {\"clawdbot\":{\"emoji\":\"\uD83D\uDDFA️\",\"requires\":{\"bins\":[\"curl\"]},\"primaryEnv\":\"AMAP_KEY\"}}\n---\n\n# 高德地图 (Amap)\n\n本技能使用高德地图 Web 服务 API 提供丰富的地理位置服务。\n\n**重要：** 使用本技能前，你必须在高德开放平台申请一个 Web 服务 API Key，并将其设置为环境变量 `AMAP_KEY`。\n\n```bash\nexport AMAP_KEY=\"你的Web服务API Key\"\n```\n\nClawdbot 会自动读取这个环境变量来调用 API。\n\n## 何时使用 (触发条件)\n\n当用户提出以下类型的请求时，应优先使用本技能：\n- \"帮我查一下[城市]的天气\"\n- \"搜索[地点]附近的[东西]\"\n- \"查找[关键词]的位置\"\n- \"从[A]到[B]怎么走？\"\n- \"查询[地址]的经纬度\"\n- \"这个坐标[经度,纬度]是哪里？\"\n\n## 核心功能与用法\n\n### 1. 天气查询\n\n用于查询指定城市的实时天气或天气预报。\n\n**注意：** API 需要城市的 `adcode`。如果不知道 adcode，可以先通过 **行政区划查询** 功能获取。\n\n#### 查询实时天气\n```bash\n# 将 [城市adcode] 替换为实际的行政区编码, 例如北京是 110000\ncurl \"https://restapi.amap.com/v3/weather/weatherInfo?key=$AMAP_KEY&city=[城市adcode]&extensions=base\"\n```\n\n#### 查询天气预报\n```bash\n# 将 [城市adcode] 替换为实际的行政区编码\ncurl \"https://restapi.amap.com/v3/weather/weatherInfo?key=$AMAP_KEY&city=[城市adcode]&extensions=all\"\n```\n\n### 2. 地点搜索 (POI)\n\n用于根据关键字在指定城市搜索地点信息。\n\n```bash\n# 将 [关键词] 和 [城市] 替换为用户提供的内容\ncurl \"https://restapi.amap.com/v3/place/text?key=$AMAP_KEY&keywords=[关键词]&city=[城市]\"\n```\n\n### 3. 驾车路径规划\n\n用于规划两个地点之间的驾车路线。\n\n**注意：** API 需要起终点的经纬度坐标。如果用户提供的是地址，需要先通过 **地理编码** 功能将地址转换为坐标。\n\n```bash\n# 将 [起点经纬度] 和 [终点经纬度] 替换为实际坐标，格式为 \"经度,纬度\"\ncurl \"https://restapi.amap.com/v3/direction/driving?key=$AMAP_KEY&origin=[起点经纬度]&destination=[终点经纬度]\"\n```\n\n### 4. 地理编码 (地址 → 坐标)\n\n将结构化的地址信息转换为经纬度坐标。\n\n```bash\n# 将 [地址] 替换为用户提供的地址\ncurl \"https://restapi.amap.com/v3/geocode/geo?key=$AMAP_KEY&address=[地址]\"\n```\n\n### 5. 逆地理编码 (坐标 → 地址)\n\n将经纬度坐标转换为结构化的地址信息。\n\n```bash\n# 将 [经纬度] 替换为实际坐标，格式为 \"经度,纬度\"\ncurl \"https://restapi.amap.com/v3/geocode/regeo?key=$AMAP_KEY&location=[经纬度]\"\n```\n\n### 6. 行政区划查询 (获取 adcode)\n\n用于查询省、市、区、街道的行政区划信息，包括 `adcode` 和边界。\n\n```bash\n# 将 [关键词] 替换为城市或区域名称，例如 \"北京市\"\ncurl \"https://restapi.amap.com/v3/config/district?key=$AMAP_KEY&keywords=[关键词]&subdistrict=0\"\n```\n","scanReport":{"filePath":"agent/skill-files/8efb8fba-bb3b-4631-ae95-d89000ca0a8d/amap.zip","securityStatus":true,"insecurityReasons":[]},"status":"PUBLISHED","masterFlag":true,"labels":null,"feature":{"exampleQuestions":["如何查询商务出差目的地的实时天气？","怎样快速搜索公司周边的商务接待餐厅？","如何规划办公地到供应商工厂的最优路线？"]},"shareWorkspaces":["84e47d28-0570-4469-b729-de76d89362f0"],"workspaceCode":"7a92789c-3882-43f5-be70-87c84b7fbede","tenant":"baseline","gmtCreate":"2026-06-08T03:20:17.410+00:00","gmtModified":"2026-06-08T03:20:17.410+00:00","creator":{"id":null,"gmtCreate":null,"gmtModified":null,"tenant":null,"uniqueCode":"7551a976815b413bb859074c9b0677d7","source":null,"outerId":null,"name":"opentrek"},"modifier":{"id":null,"gmtCreate":null,"gmtModified":null,"tenant":null,"uniqueCode":"4e01afc2494d40d7aff9145504a36a14","source":null,"outerId":null,"name":"长堤"},"skillCategory":"workspace","installStatus":null,"exampleQuestions":["如何查询商务出差目的地的实时天气？","怎样快速搜索公司周边的商务接待餐厅？","如何规划办公地到供应商工厂的最优路线？"],"newVersionFlag":null}],"pageSize":10,"current":1,"totalPages":1},"errorCode":null,"errorMsg":null,"extraData":null,"traceId":null,"env":null,"other":null,"errorMessage":null,"firstErrorMessage":null,"failure":false}
```

## 状态码说明

### 网关异常状态码说明
| Http状态码 | 错误描述 | 错误释义 |
| --- | --- | --- |
| 401 | GATEWAY APP_KEY MISSING! | 网关必填参数缺失 |
| 401 | GATEWAY APP_KEY WRONG! | 鉴权失败,无效 APP_KEY |
| 401 | GATEWAY APP_KEY ALREADY EXPIRED! | 鉴权失败,APP_KEY 已过期 |
| 401 | GATEWAY ROLE NOT MATCH! | 鉴权失败,当前 APP_KEY 归属用户对应的角色不匹配 |
| 401 | GATEWAY ROLE HAS EXPIRED! | 鉴权失败,当前 APP_KEY 归属用户对应的角色已过期 |
| 403 | GATEWAY APP_PATH NOT FOUND! | 无效的服务调用路径 |
| 403 | GATEWAY APP_PATH NOT REGISTER! | 当前服务调用路径未注册 |
| 429 | GATEWAY LIMIT ! | 服务触发限流,请稍后再试 |
| 429 | GATEWAY LIMIT CURRENT CALL TYPE ! | 服务触发限流,请稍后再试 |
| 403 | GATEWAY HEADER PARAMETER MISSING! | 业务所需必填参数缺失 |
| 403 | GATEWAY PARAMETER WORKSPACE NO MATCH! | 传递的工作空间编码与APP_KEY归属用户关联的工作空间编码不匹配 |
| 401 | GATEWAY AUTH_TYPE WRONG! | 鉴权失败,不支持的鉴权方式 |
| 401 | GATEWAY AUTH_USER NOT MATCH WRONG! | 鉴权失败,AK用户信息不匹配 |
| 401 | GATEWAY AUTH_USER_ROLE WRONG! | 鉴权失败,用户角色不匹配 |


---

# 查询Skill详情

- **分类路径**: 平台功能类 / 智能体管理 / SKILL HUB
- **API Code**: agent.api.skill.getone
- **唯一编码**: sfm.api.openapi-agent.agent.api.skill.getone
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:30226/gatectl/agent/api/skill/getOne

## 接口说明

根据skillCode查询单个Skill的详细信息。可以通过查看请求示例，点击 curl 命令示例右侧的调试按钮验证业务接口调用效果。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| x-sfm-workspacecode | 目标工作空间 | String | 是 | your_workspace_code |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| skillCode | Skill唯一标识 | String | 是 | bf1d378c-531d-4927-be3f-043440a4998b |
| skillVersion | Skill版本号，不传则查询最新版本 | String | 否 | 1779441957363 |

## 响应参数

### 请求参数
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | Boolean | 是 | true |
| data | Skill详情数据 | Object | 是 | {} |
| errorCode | 错误码 | String | 是 |  |
| errorMsg | 错误描述 | String | 是 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' 'http://10.128.203.200:30226/gatectl/agent/api/skill/getOne' \
-H 'Content-Type: application/json' \
-H 'x-sfm-workspacecode: xxx' \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-d '{"skillCode": "sk-abc123"}'
```

## 响应示例

### 返回数据
```
{"errorMessages":[],"success":true,"data":{"id":105,"skillCode":"c32e0b39-dfbe-45d7-89b2-23226465a12a","skillVersion":"1780888817410","skillAlias":"asdf","name":"amap","description":"使用高德地图Web服务API进行地点搜索、天气查询和路线规划。","skillType":"FILE","zipUrl":"http://sfm-lite-0518.oss-cn-hangzhou.aliyuncs.com/agent/skill-files/8efb8fba-bb3b-4631-ae95-d89000ca0a8d/amap.zip?Expires=1784502958&OSSAccessKeyId=LTAI5tNW8bc4zmAkqZLzNvcB&Signature=wOgYbK1TpBsKTDKzk8AHh6u2Wh0%3D","skillRefs":null,"skillMd":"---\nname: amap\ndescription: 使用高德地图Web服务API进行地点搜索、天气查询和路线规划。\nhomepage: https://lbs.amap.com/\nmetadata: {\"clawdbot\":{\"emoji\":\"\uD83D\uDDFA️\",\"requires\":{\"bins\":[\"curl\"]},\"primaryEnv\":\"AMAP_KEY\"}}\n---\n\n# 高德地图 (Amap)\n\n本技能使用高德地图 Web 服务 API 提供丰富的地理位置服务。\n\n**重要：** 使用本技能前，你必须在高德开放平台申请一个 Web 服务 API Key，并将其设置为环境变量 `AMAP_KEY`。\n\n```bash\nexport AMAP_KEY=\"你的Web服务API Key\"\n```\n\nClawdbot 会自动读取这个环境变量来调用 API。\n\n## 何时使用 (触发条件)\n\n当用户提出以下类型的请求时，应优先使用本技能：\n- \"帮我查一下[城市]的天气\"\n- \"搜索[地点]附近的[东西]\"\n- \"查找[关键词]的位置\"\n- \"从[A]到[B]怎么走？\"\n- \"查询[地址]的经纬度\"\n- \"这个坐标[经度,纬度]是哪里？\"\n\n## 核心功能与用法\n\n### 1. 天气查询\n\n用于查询指定城市的实时天气或天气预报。\n\n**注意：** API 需要城市的 `adcode`。如果不知道 adcode，可以先通过 **行政区划查询** 功能获取。\n\n#### 查询实时天气\n```bash\n# 将 [城市adcode] 替换为实际的行政区编码, 例如北京是 110000\ncurl \"https://restapi.amap.com/v3/weather/weatherInfo?key=$AMAP_KEY&city=[城市adcode]&extensions=base\"\n```\n\n#### 查询天气预报\n```bash\n# 将 [城市adcode] 替换为实际的行政区编码\ncurl \"https://restapi.amap.com/v3/weather/weatherInfo?key=$AMAP_KEY&city=[城市adcode]&extensions=all\"\n```\n\n### 2. 地点搜索 (POI)\n\n用于根据关键字在指定城市搜索地点信息。\n\n```bash\n# 将 [关键词] 和 [城市] 替换为用户提供的内容\ncurl \"https://restapi.amap.com/v3/place/text?key=$AMAP_KEY&keywords=[关键词]&city=[城市]\"\n```\n\n### 3. 驾车路径规划\n\n用于规划两个地点之间的驾车路线。\n\n**注意：** API 需要起终点的经纬度坐标。如果用户提供的是地址，需要先通过 **地理编码** 功能将地址转换为坐标。\n\n```bash\n# 将 [起点经纬度] 和 [终点经纬度] 替换为实际坐标，格式为 \"经度,纬度\"\ncurl \"https://restapi.amap.com/v3/direction/driving?key=$AMAP_KEY&origin=[起点经纬度]&destination=[终点经纬度]\"\n```\n\n### 4. 地理编码 (地址 → 坐标)\n\n将结构化的地址信息转换为经纬度坐标。\n\n```bash\n# 将 [地址] 替换为用户提供的地址\ncurl \"https://restapi.amap.com/v3/geocode/geo?key=$AMAP_KEY&address=[地址]\"\n```\n\n### 5. 逆地理编码 (坐标 → 地址)\n\n将经纬度坐标转换为结构化的地址信息。\n\n```bash\n# 将 [经纬度] 替换为实际坐标，格式为 \"经度,纬度\"\ncurl \"https://restapi.amap.com/v3/geocode/regeo?key=$AMAP_KEY&location=[经纬度]\"\n```\n\n### 6. 行政区划查询 (获取 adcode)\n\n用于查询省、市、区、街道的行政区划信息，包括 `adcode` 和边界。\n\n```bash\n# 将 [关键词] 替换为城市或区域名称，例如 \"北京市\"\ncurl \"https://restapi.amap.com/v3/config/district?key=$AMAP_KEY&keywords=[关键词]&subdistrict=0\"\n```\n","scanReport":{"filePath":"agent/skill-files/8efb8fba-bb3b-4631-ae95-d89000ca0a8d/amap.zip","securityStatus":true,"insecurityReasons":[]},"status":"PUBLISHED","masterFlag":true,"labels":null,"feature":{"exampleQuestions":["如何查询商务出差目的地的实时天气？","怎样快速搜索公司周边的商务接待餐厅？","如何规划办公地到供应商工厂的最优路线？"]},"shareWorkspaces":["84e47d28-0570-4469-b729-de76d89362f0"],"workspaceCode":"7a92789c-3882-43f5-be70-87c84b7fbede","tenant":"baseline","gmtCreate":"2026-06-08T03:20:17.410+00:00","gmtModified":"2026-06-08T03:20:17.410+00:00","creator":{"id":null,"gmtCreate":null,"gmtModified":null,"tenant":null,"uniqueCode":"7551a976815b413bb859074c9b0677d7","source":null,"outerId":null,"name":"opentrek"},"modifier":{"id":null,"gmtCreate":null,"gmtModified":null,"tenant":null,"uniqueCode":"4e01afc2494d40d7aff9145504a36a14","source":null,"outerId":null,"name":"长堤"},"skillCategory":"workspace","installStatus":null,"exampleQuestions":null,"newVersionFlag":null},"errorCode":null,"errorMsg":null,"extraData":null,"traceId":null,"env":null,"other":null,"errorMessage":null,"firstErrorMessage":null,"failure":false}
```

## 状态码说明

### 网关异常状态码说明
| Http状态码 | 错误描述 | 错误释义 |
| --- | --- | --- |
| 401 | GATEWAY APP_KEY MISSING! | 网关必填参数缺失 |
| 401 | GATEWAY APP_KEY WRONG! | 鉴权失败,无效 APP_KEY |
| 401 | GATEWAY APP_KEY ALREADY EXPIRED! | 鉴权失败,APP_KEY 已过期 |
| 401 | GATEWAY ROLE NOT MATCH! | 鉴权失败,当前 APP_KEY 归属用户对应的角色不匹配 |
| 401 | GATEWAY ROLE HAS EXPIRED! | 鉴权失败,当前 APP_KEY 归属用户对应的角色已过期 |
| 403 | GATEWAY APP_PATH NOT FOUND! | 无效的服务调用路径 |
| 403 | GATEWAY APP_PATH NOT REGISTER! | 当前服务调用路径未注册 |
| 429 | GATEWAY LIMIT ! | 服务触发限流,请稍后再试 |
| 429 | GATEWAY LIMIT CURRENT CALL TYPE ! | 服务触发限流,请稍后再试 |
| 403 | GATEWAY HEADER PARAMETER MISSING! | 业务所需必填参数缺失 |
| 403 | GATEWAY PARAMETER WORKSPACE NO MATCH! | 传递的工作空间编码与APP_KEY归属用户关联的工作空间编码不匹配 |
| 401 | GATEWAY AUTH_TYPE WRONG! | 鉴权失败,不支持的鉴权方式 |
| 401 | GATEWAY AUTH_USER NOT MATCH WRONG! | 鉴权失败,AK用户信息不匹配 |
| 401 | GATEWAY AUTH_USER_ROLE WRONG! | 鉴权失败,用户角色不匹配 |


---

# 创建Skill

- **分类路径**: 平台功能类 / 智能体管理 / SKILL HUB
- **API Code**: agent.api.skill.create
- **唯一编码**: sfm.api.openapi-agent.agent.api.skill.create
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:30226/gatectl/agent/api/skill/create

## 接口说明

创建一个新的Skill，支持ZIP/Tool/Workflow等模式。可以通过查看请求示例，点击 curl 命令示例右侧的调试按钮验证业务接口调用效果。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| x-sfm-workspacecode | 目标工作空间 | String | 是 | your_workspace_code |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| skillAlias | Skill别名 | String | 是 | my-skill |
| skillType | Skill类型，FILE/TOOL/WORKFLOW | String | 是 | FILE |
| zipUrl | ZIP文件下载URL | String | 否 |  |
| skillMd | Skill MD内容 | String | 否 |  |
| scanReport | 扫描报告 | Object | 否 | {} |
| skillRefs | 关联的Agent/Tool列表 | List<Object> | 否 | [] |

## 响应参数

### 请求参数
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | Boolean | 是 | true |
| data | 创建的Skill数据 | Object | 是 | {} |
| data.skillCode | Skill唯一标识 | String | 是 | sk-abc123 |
| data.skillAlias | Skill别名 | String | 是 | my-skill |
| data.skillType | Skill类型 | String | 是 | FILE |
| data.version | Skill版本 | String | 是 | 1716800000000 |
| data.workspaceCode | 所属工作空间编码 | String | 是 | baseline |
| data.gmtCreate | 创建时间 | String | 是 | 2025-08-29T11:43:54.722+00:00 |
| errorCode | 错误码 | String | 是 |  |
| errorMsg | 错误描述 | String | 是 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' 'http://10.128.203.200:30226/gatectl/agent/api/skill/create' \
-H 'Content-Type: application/json' \
-H 'x-sfm-workspacecode: xxx' \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-d '{"skillAlias": "my-skill","skillType": "FILE","zipUrl": "http://xxx.com/xxx.zip"}'
```

## 响应示例

### 返回数据
```
{"errorMessages":[],"success":true,"data":{"id":118,"skillCode":"6a4b68c2-0774-4a40-a77e-bfe1e5673d36","skillVersion":"1780906143961","skillAlias":"my-scan-skill","name":"skill-vetter","description":"Security-first skill vetting for AI agents. Use before installing any skill from ClawdHub, GitHub, or other sources. Checks for red flags, permission scope, and suspicious patterns.","skillType":"FILE","zipUrl":null,"skillRefs":null,"skillMd":"---\nname: skill-vetter\nversion: 1.0.0\ndescription: Security-first skill vetting for AI agents. Use before installing any skill from ClawdHub, GitHub, or other sources. Checks for red flags, permission scope, and suspicious patterns.\n---\n\n# Skill Vetter \uD83D\uDD12\n\nSecurity-first vetting protocol for AI agent skills. **Never install a skill without vetting it first.**\n\n## When to Use\n\n- Before installing any skill from ClawdHub\n- Before running skills from GitHub repos\n- When evaluating skills shared by other agents\n- Anytime you're asked to install unknown code\n\n## Vetting Protocol\n\n### Step 1: Source Check\n\n```\nQuestions to answer:\n- [ ] Where did this skill come from?\n- [ ] Is the author known/reputable?\n- [ ] How many downloads/stars does it have?\n- [ ] When was it last updated?\n- [ ] Are there reviews from other agents?\n```\n\n### Step 2: Code Review (MANDATORY)\n\nRead ALL files in the skill. Check for these **RED FLAGS**:\n\n```\n\uD83D\uDEA8 REJECT IMMEDIATELY IF YOU SEE:\n─────────────────────────────────────────\n• curl/wget to unknown URLs\n• Sends data to external servers\n• Requests credentials/tokens/API keys\n• Reads ~/.ssh, ~/.aws, ~/.config without clear reason\n• Accesses MEMORY.md, USER.md, SOUL.md, IDENTITY.md\n• Uses base64 decode on anything\n• Uses eval() or exec() with external input\n• Modifies system files outside workspace\n• Installs packages without listing them\n• Network calls to IPs instead of domains\n• Obfuscated code (compressed, encoded, minified)\n• Requests elevated/sudo permissions\n• Accesses browser cookies/sessions\n• Touches credential files\n─────────────────────────────────────────\n```\n\n### Step 3: Permission Scope\n\n```\nEvaluate:\n- [ ] What files does it need to read?\n- [ ] What files does it need to write?\n- [ ] What commands does it run?\n- [ ] Does it need network access? To where?\n- [ ] Is the scope minimal for its stated purpose?\n```\n\n### Step 4: Risk Classification\n\n| Risk Level | Examples | Action |\n|------------|----------|--------|\n| \uD83D\uDFE2 LOW | Notes, weather, formatting | Basic review, install OK |\n| \uD83D\uDFE1 MEDIUM | File ops, browser, APIs | Full code review required |\n| \uD83D\uDD34 HIGH | Credentials, trading, system | Human approval required |\n| ⛔ EXTREME | Security configs, root access | Do NOT install |\n\n## Output Format\n\nAfter vetting, produce this report:\n\n```\nSKILL VETTING REPORT\n═══════════════════════════════════════\nSkill: [name]\nSource: [ClawdHub / GitHub / other]\nAuthor: [username]\nVersion: [version]\n───────────────────────────────────────\nMETRICS:\n• Downloads/Stars: [count]\n• Last Updated: [date]\n• Files Reviewed: [count]\n───────────────────────────────────────\nRED FLAGS: [None / List them]\n\nPERMISSIONS NEEDED:\n• Files: [list or \"None\"]\n• Network: [list or \"None\"]  \n• Commands: [list or \"None\"]\n───────────────────────────────────────\nRISK LEVEL: [\uD83D\uDFE2 LOW / \uD83D\uDFE1 MEDIUM / \uD83D\uDD34 HIGH / ⛔ EXTREME]\n\nVERDICT: [✅ SAFE TO INSTALL / ⚠️ INSTALL WITH CAUTION / ❌ DO NOT INSTALL]\n\nNOTES: [Any observations]\n═══════════════════════════════════════\n```\n\n## Quick Vet Commands\n\nFor GitHub-hosted skills:\n```bash\n# Check repo stats\ncurl -s \"https://api.github.com/repos/OWNER/REPO\" | jq '{stars: .stargazers_count, forks: .forks_count, updated: .updated_at}'\n\n# List skill files\ncurl -s \"https://api.github.com/repos/OWNER/REPO/contents/skills/SKILL_NAME\" | jq '.[].name'\n\n# Fetch and review SKILL.md\ncurl -s \"https://raw.githubusercontent.com/OWNER/REPO/main/skills/SKILL_NAME/SKILL.md\"\n```\n\n## Trust Hierarchy\n\n1. **Official OpenClaw skills** → Lower scrutiny (still review)\n2. **High-star repos (1000+)** → Moderate scrutiny\n3. **Known authors** → Moderate scrutiny\n4. **New/unknown sources** → Maximum scrutiny\n5. **Skills requesting credentials** → Human approval always\n\n## Remember\n\n- No skill is worth compromising security\n- When in doubt, don't install\n- Ask your human for high-risk decisions\n- Document what you vet for future reference\n\n---\n\n*Paranoia is a feature.* \uD83D\uDD12\uD83E\uDD80\n","scanReport":{"filePath":"http://sfm-lite-0518.oss-cn-hangzhou.aliyuncs.com/agent/skill-files/14ccb74d-c0a0-4959-b7e2-72d8bc3df83e/skill-vetter.zip?Expires=1780909046&OSSAccessKeyId=LTAI5tNW8bc4zmAkqZLzNvcB&Signature=5UCeINi8dgzWnDDvpO0%2FO7tl%2FZY%3D","securityStatus":true,"insecurityReasons":[]},"status":"PUBLISHED","masterFlag":true,"labels":null,"feature":null,"shareWorkspaces":null,"workspaceCode":"7a92789c-3882-43f5-be70-87c84b7fbede","tenant":"baseline","gmtCreate":"2026-06-08T08:09:03.962+00:00","gmtModified":"2026-06-08T08:09:03.962+00:00","creator":{"id":null,"gmtCreate":null,"gmtModified":null,"tenant":null,"uniqueCode":"7551a976815b413bb859074c9b0677d7","source":null,"outerId":null,"name":"opentrek"},"modifier":{"id":null,"gmtCreate":null,"gmtModified":null,"tenant":null,"uniqueCode":"7551a976815b413bb859074c9b0677d7","source":null,"outerId":null,"name":"opentrek"},"skillCategory":"workspace","installStatus":null,"exampleQuestions":null,"newVersionFlag":null},"errorCode":null,"errorMsg":null,"extraData":null,"traceId":null,"env":null,"other":null,"errorMessage":null,"firstErrorMessage":null,"failure":false}
```

## 状态码说明

### 网关异常状态码说明
| Http状态码 | 错误描述 | 错误释义 |
| --- | --- | --- |
| 401 | GATEWAY APP_KEY MISSING! | 网关必填参数缺失 |
| 401 | GATEWAY APP_KEY WRONG! | 鉴权失败,无效 APP_KEY |
| 401 | GATEWAY APP_KEY ALREADY EXPIRED! | 鉴权失败,APP_KEY 已过期 |
| 401 | GATEWAY ROLE NOT MATCH! | 鉴权失败,当前 APP_KEY 归属用户对应的角色不匹配 |
| 401 | GATEWAY ROLE HAS EXPIRED! | 鉴权失败,当前 APP_KEY 归属用户对应的角色已过期 |
| 403 | GATEWAY APP_PATH NOT FOUND! | 无效的服务调用路径 |
| 403 | GATEWAY APP_PATH NOT REGISTER! | 当前服务调用路径未注册 |
| 429 | GATEWAY LIMIT ! | 服务触发限流,请稍后再试 |
| 429 | GATEWAY LIMIT CURRENT CALL TYPE ! | 服务触发限流,请稍后再试 |
| 403 | GATEWAY HEADER PARAMETER MISSING! | 业务所需必填参数缺失 |
| 403 | GATEWAY PARAMETER WORKSPACE NO MATCH! | 传递的工作空间编码与APP_KEY归属用户关联的工作空间编码不匹配 |
| 401 | GATEWAY AUTH_TYPE WRONG! | 鉴权失败,不支持的鉴权方式 |
| 401 | GATEWAY AUTH_USER NOT MATCH WRONG! | 鉴权失败,AK用户信息不匹配 |
| 401 | GATEWAY AUTH_USER_ROLE WRONG! | 鉴权失败,用户角色不匹配 |


---

# 分享Skill

- **分类路径**: 平台功能类 / 智能体管理 / SKILL HUB
- **API Code**: agent.api.skill.share
- **唯一编码**: sfm.api.openapi-agent.agent.api.skill.share
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:30226/gatectl/agent/api/skill/share

## 接口说明

将Skill分享到其他工作空间。可以通过查看请求示例，点击 curl 命令示例右侧的调试按钮验证业务接口调用效果。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| x-sfm-workspacecode | 目标工作空间 | String | 是 | your_workspace_code |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| skillCode | Skill唯一标识 | String | 是 | sk-abc123 |
| shareWorkspaces | 目标工作空间列表 | List<String> | 否 | ["workspace-1", "workspace-2"] |
| allFlag | 是否分享到所有空间 | Boolean | 否 | false |

## 响应参数

### 请求参数
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | Boolean | 是 | true |
| errorCode | 错误码 | String | 是 |  |
| errorMsg | 错误描述 | String | 是 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' 'http://10.128.203.200:30226/gatectl/agent/api/skill/share' \
-H 'Content-Type: application/json' \
-H 'x-sfm-workspacecode: xxx' \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-d '{"skillCode": "sk-abc123","shareWorkspaces": ["workspace-1"],"allFlag": false}'
```

## 响应示例

### 返回数据
```
{
    "skillCode": "d001c015-9008-456b-8f0b-28562902df11",
    "shareWorkspaces": [
        "84e47d28-0570-4469-b729-de76d89362f0"
    ],
    "allFlag": false
}
```

## 状态码说明

### 网关异常状态码说明
| Http状态码 | 错误描述 | 错误释义 |
| --- | --- | --- |
| 401 | GATEWAY APP_KEY MISSING! | 网关必填参数缺失 |
| 401 | GATEWAY APP_KEY WRONG! | 鉴权失败,无效 APP_KEY |
| 401 | GATEWAY APP_KEY ALREADY EXPIRED! | 鉴权失败,APP_KEY 已过期 |
| 401 | GATEWAY ROLE NOT MATCH! | 鉴权失败,当前 APP_KEY 归属用户对应的角色不匹配 |
| 401 | GATEWAY ROLE HAS EXPIRED! | 鉴权失败,当前 APP_KEY 归属用户对应的角色已过期 |
| 403 | GATEWAY APP_PATH NOT FOUND! | 无效的服务调用路径 |
| 403 | GATEWAY APP_PATH NOT REGISTER! | 当前服务调用路径未注册 |
| 429 | GATEWAY LIMIT ! | 服务触发限流,请稍后再试 |
| 429 | GATEWAY LIMIT CURRENT CALL TYPE ! | 服务触发限流,请稍后再试 |
| 403 | GATEWAY HEADER PARAMETER MISSING! | 业务所需必填参数缺失 |
| 403 | GATEWAY PARAMETER WORKSPACE NO MATCH! | 传递的工作空间编码与APP_KEY归属用户关联的工作空间编码不匹配 |
| 401 | GATEWAY AUTH_TYPE WRONG! | 鉴权失败,不支持的鉴权方式 |
| 401 | GATEWAY AUTH_USER NOT MATCH WRONG! | 鉴权失败,AK用户信息不匹配 |
| 401 | GATEWAY AUTH_USER_ROLE WRONG! | 鉴权失败,用户角色不匹配 |


---

# 更新Skill

- **分类路径**: 平台功能类 / 智能体管理 / SKILL HUB
- **API Code**: agent.api.skill.update
- **唯一编码**: sfm.api.openapi-agent.agent.api.skill.update
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:30226/gatectl/agent/api/skill/update

## 接口说明

更新已有的Skill信息。可以通过查看请求示例，点击 curl 命令示例右侧的调试按钮验证业务接口调用效果。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| x-sfm-workspacecode | 目标工作空间 | String | 是 | your_workspace_code |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| skillCode | Skill唯一标识 | String | 是 | sk-abc123 |
| skillAlias | Skill别名 | String | 否 | my-skill-updated |
| skillType | Skill类型，FILE/TOOL/WORKFLOW | String | 否 | FILE |
| zipUrl | ZIP文件下载URL | String | 否 |  |
| skillMd | Skill MD内容 | String | 否 |  |
| scanReport | 扫描报告 | Object | 否 | {} |
| skillRefs | 关联的Agent/Tool列表 | List<Object> | 否 | [] |

## 响应参数

### 请求参数
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | Boolean | 是 | true |
| errorCode | 错误码 | String | 是 |  |
| errorMsg | 错误描述 | String | 是 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' 'http://10.128.203.200:30226/gatectl/agent/api/skill/update' \
-H 'Content-Type: application/json' \
-H 'x-sfm-workspacecode: xxx' \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-d '{"skillCode": "sk-abc123","skillAlias": "my-skill-updated","zipUrl": "http://xxx.com/xxx.zip"}'
```

## 响应示例

### 返回数据
```
{"errorMessages":[],"success":true,"data":null,"errorCode":null,"errorMsg":null,"extraData":null,"traceId":null,"env":null,"other":null,"errorMessage":null,"firstErrorMessage":null,"failure":false}
```

## 状态码说明

### 网关异常状态码说明
| Http状态码 | 错误描述 | 错误释义 |
| --- | --- | --- |
| 401 | GATEWAY APP_KEY MISSING! | 网关必填参数缺失 |
| 401 | GATEWAY APP_KEY WRONG! | 鉴权失败,无效 APP_KEY |
| 401 | GATEWAY APP_KEY ALREADY EXPIRED! | 鉴权失败,APP_KEY 已过期 |
| 401 | GATEWAY ROLE NOT MATCH! | 鉴权失败,当前 APP_KEY 归属用户对应的角色不匹配 |
| 401 | GATEWAY ROLE HAS EXPIRED! | 鉴权失败,当前 APP_KEY 归属用户对应的角色已过期 |
| 403 | GATEWAY APP_PATH NOT FOUND! | 无效的服务调用路径 |
| 403 | GATEWAY APP_PATH NOT REGISTER! | 当前服务调用路径未注册 |
| 429 | GATEWAY LIMIT ! | 服务触发限流,请稍后再试 |
| 429 | GATEWAY LIMIT CURRENT CALL TYPE ! | 服务触发限流,请稍后再试 |
| 403 | GATEWAY HEADER PARAMETER MISSING! | 业务所需必填参数缺失 |
| 403 | GATEWAY PARAMETER WORKSPACE NO MATCH! | 传递的工作空间编码与APP_KEY归属用户关联的工作空间编码不匹配 |
| 401 | GATEWAY AUTH_TYPE WRONG! | 鉴权失败,不支持的鉴权方式 |
| 401 | GATEWAY AUTH_USER NOT MATCH WRONG! | 鉴权失败,AK用户信息不匹配 |
| 401 | GATEWAY AUTH_USER_ROLE WRONG! | 鉴权失败,用户角色不匹配 |


---

# 扫描Skill ZIP包

- **分类路径**: 平台功能类 / 智能体管理 / SKILL HUB
- **API Code**: agent.api.skill.scanzip
- **唯一编码**: sfm.api.openapi-agent.agent.api.skill.scanzip
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:30226/gatectl/agent/api/skill/scanZip

## 接口说明

扫描上传的Skill ZIP包，解析包内容并返回扫描报告。可以通过查看请求示例，点击 curl 命令示例右侧的调试按钮验证业务接口调用效果。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| x-sfm-workspacecode | 目标工作空间 | String | 是 | your_workspace_code |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| zipUrl | ZIP文件可访问的URL | String | 是 | /path/to/skill.zip |

## 响应参数

### 请求参数
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | Boolean | 是 | true |
| data | 扫描报告 | Object | 是 | {} |
| errorCode | 错误码 | String | 是 |  |
| errorMsg | 错误描述 | String | 是 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' 'http://10.128.203.200:30226/gatectl/agent/api/skill/scanZip' \
-H 'Content-Type: application/json' \
-H 'x-sfm-workspacecode: xxx' \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-d '{"zipUrl": "http://xxx.com/xxx.zip"}'
```

## 响应示例

### 返回数据
```
{"errorMessages":[],"success":true,"data":{"filePath":"http://sfm-lite-0518.oss-cn-hangzhou.aliyuncs.com/agent/skill-files/14ccb74d-c0a0-4959-b7e2-72d8bc3df83e/skill-vetter.zip?Expires=1780909046&OSSAccessKeyId=LTAI5tNW8bc4zmAkqZLzNvcB&Signature=5UCeINi8dgzWnDDvpO0%2FO7tl%2FZY%3D","securityStatus":true,"insecurityReasons":[]},"errorCode":null,"errorMsg":null,"extraData":null,"traceId":null,"env":null,"other":null,"errorMessage":null,"firstErrorMessage":null,"failure":false}
```

## 状态码说明

### 网关异常状态码说明
| Http状态码 | 错误描述 | 错误释义 |
| --- | --- | --- |
| 401 | GATEWAY APP_KEY MISSING! | 网关必填参数缺失 |
| 401 | GATEWAY APP_KEY WRONG! | 鉴权失败,无效 APP_KEY |
| 401 | GATEWAY APP_KEY ALREADY EXPIRED! | 鉴权失败,APP_KEY 已过期 |
| 401 | GATEWAY ROLE NOT MATCH! | 鉴权失败,当前 APP_KEY 归属用户对应的角色不匹配 |
| 401 | GATEWAY ROLE HAS EXPIRED! | 鉴权失败,当前 APP_KEY 归属用户对应的角色已过期 |
| 403 | GATEWAY APP_PATH NOT FOUND! | 无效的服务调用路径 |
| 403 | GATEWAY APP_PATH NOT REGISTER! | 当前服务调用路径未注册 |
| 429 | GATEWAY LIMIT ! | 服务触发限流,请稍后再试 |
| 429 | GATEWAY LIMIT CURRENT CALL TYPE ! | 服务触发限流,请稍后再试 |
| 403 | GATEWAY HEADER PARAMETER MISSING! | 业务所需必填参数缺失 |
| 403 | GATEWAY PARAMETER WORKSPACE NO MATCH! | 传递的工作空间编码与APP_KEY归属用户关联的工作空间编码不匹配 |
| 401 | GATEWAY AUTH_TYPE WRONG! | 鉴权失败,不支持的鉴权方式 |
| 401 | GATEWAY AUTH_USER NOT MATCH WRONG! | 鉴权失败,AK用户信息不匹配 |
| 401 | GATEWAY AUTH_USER_ROLE WRONG! | 鉴权失败,用户角色不匹配 |


---

# 删除Skill

- **分类路径**: 平台功能类 / 智能体管理 / SKILL HUB
- **API Code**: agent.api.skill.delete
- **唯一编码**: sfm.api.openapi-agent.agent.api.skill.delete
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:30226/gatectl/agent/api/skill/delete

## 接口说明

删除指定的Skill。可以通过查看请求示例，点击 curl 命令示例右侧的调试按钮验证业务接口调用效果。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| x-sfm-workspacecode | 目标工作空间 | String | 是 | your_workspace_code |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| skillCode | Skill唯一标识 | String | 是 | sk-abc123 |
| skillVersion | Skill版本号，不传则删除所有版本 | String | 否 |  |

## 响应参数

### 请求参数
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | Boolean | 是 | true |
| errorCode | 错误码 | String | 是 |  |
| errorMsg | 错误描述 | String | 是 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' 'http://10.128.203.200:30226/gatectl/agent/api/skill/delete' \
-H 'Content-Type: application/json' \
-H 'x-sfm-workspacecode: xxx' \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-d '{"skillCode": "sk-abc123"}'
```

## 响应示例

### 返回数据
```
{"errorMessages":[],"success":true,"data":null,"errorCode":null,"errorMsg":null,"extraData":null,"traceId":null,"env":null,"other":null,"errorMessage":null,"firstErrorMessage":null,"failure":false}
```

## 状态码说明

### 网关异常状态码说明
| Http状态码 | 错误描述 | 错误释义 |
| --- | --- | --- |
| 401 | GATEWAY APP_KEY MISSING! | 网关必填参数缺失 |
| 401 | GATEWAY APP_KEY WRONG! | 鉴权失败,无效 APP_KEY |
| 401 | GATEWAY APP_KEY ALREADY EXPIRED! | 鉴权失败,APP_KEY 已过期 |
| 401 | GATEWAY ROLE NOT MATCH! | 鉴权失败,当前 APP_KEY 归属用户对应的角色不匹配 |
| 401 | GATEWAY ROLE HAS EXPIRED! | 鉴权失败,当前 APP_KEY 归属用户对应的角色已过期 |
| 403 | GATEWAY APP_PATH NOT FOUND! | 无效的服务调用路径 |
| 403 | GATEWAY APP_PATH NOT REGISTER! | 当前服务调用路径未注册 |
| 429 | GATEWAY LIMIT ! | 服务触发限流,请稍后再试 |
| 429 | GATEWAY LIMIT CURRENT CALL TYPE ! | 服务触发限流,请稍后再试 |
| 403 | GATEWAY HEADER PARAMETER MISSING! | 业务所需必填参数缺失 |
| 403 | GATEWAY PARAMETER WORKSPACE NO MATCH! | 传递的工作空间编码与APP_KEY归属用户关联的工作空间编码不匹配 |
| 401 | GATEWAY AUTH_TYPE WRONG! | 鉴权失败,不支持的鉴权方式 |
| 401 | GATEWAY AUTH_USER NOT MATCH WRONG! | 鉴权失败,AK用户信息不匹配 |
| 401 | GATEWAY AUTH_USER_ROLE WRONG! | 鉴权失败,用户角色不匹配 |


---

# 生成Skill MD

- **分类路径**: 平台功能类 / 智能体管理 / SKILL HUB
- **API Code**: agent.api.skill.generateskillmd
- **唯一编码**: sfm.api.openapi-agent.agent.api.skill.generateskillmd
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:30226/gatectl/agent/api/skill/generateSkillMD

## 接口说明

根据参数自动生成Skill的Markdown描述文档。可以通过查看请求示例，点击 curl 命令示例右侧的调试按钮验证业务接口调用效果。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| x-sfm-workspacecode | 目标工作空间 | String | 是 | your_workspace_code |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| skillAlias | Skill别名 | String | 是 | my-skill |
| skillType | Skill类型 | String | 是 | TOOL |
| skillRefs | 关联的Agent/Tool列表 | List<Object> | 否 | [] |

## 响应参数

### 请求参数
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | Boolean | 是 | true |
| data | 生成的Skill MD内容 | String | 是 | # My Skill ... |
| errorCode | 错误码 | String | 是 |  |
| errorMsg | 错误描述 | String | 是 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' 'http://10.128.203.200:30226/gatectl/agent/api/skill/generateSkillMD' \
-H 'Content-Type: application/json' \
-H 'x-sfm-workspacecode: xxx' \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-d '{"skillAlias": "my-skill","skillType": "FILE","enableLlm": true}'
```

## 响应示例

### 返回数据
```
{"errorMessages":[],"success":true,"data":"---\r\nname:   \r\ndescription: \"Execute platform API tools via ibp-agent. Includes: (1) 支持开发者将夸克搜索能力无缝集成至大模型应用中，实现网页内容检索、实时资讯获取等功能。. \r\nUse when the user needs to call standardized platform APIs for CRUD operations, data queries, or system integrations.\"\r\n---\r\n\r\n# Platform API Tool\r\n\r\nExecute platform API tools through ibp-agent's standardized API gateway.\r\n\r\n## Tool Structure\r\n\r\nAn API Skill contains 1 tool definitions:\r\n\r\n**Tool 1:**\n```json\n{\n\t\"desc\":\"支持开发者将夸克搜索能力无缝集成至大模型应用中，实现网页内容检索、实时资讯获取等功能。\",\n\t\"toolParam\":[\n\t\t{\n\t\t\t\"fieldCode\":\"query\",\n\t\t\t\"fieldType\":\"STRING\",\n\t\t\t\"required\":true,\n\t\t\t\"fieldDesc\":\"用户搜索信息\",\n\t\t\t\"fieldDemo\":\"\"\n\t\t},\n\t\t{\n\t\t\t\"fieldCode\":\"whiteSites\",\n\t\t\t\"fieldType\":\"LIST_STRING\",\n\t\t\t\"required\":false,\n\t\t\t\"fieldDesc\":\"白名单站点列表\",\n\t\t\t\"fieldDemo\":\"baidu.com\"\n\t\t},\n\t\t{\n\t\t\t\"fieldCode\":\"startPublishedDate\",\n\t\t\t\"fieldType\":\"STRING\",\n\t\t\t\"required\":false,\n\t\t\t\"fieldDesc\":\"发布时间\",\n\t\t\t\"fieldDemo\":\"2025-07-01\"\n\t\t}\n\t]\n}\n```\n\n\r\n\r\n## Usage\r\n\r\nCall the `executePlatformApiTool` with toolCode, toolVersion, and toolParam:\r\n\r\n```json\n[\n\t{\n\t\t\"toolParam\":\"{\\\"query\\\":{},\\\"whiteSites\\\":{},\\\"startPublishedDate\\\":{}}\"\n\t}\n]\n```\n\r\n\r\n## toolParam Schema\r\n\r\nThe toolParam is built from the tool's `toolParam` field definition:\r\n\r\n**Example fields:**\n\n### Tool: 10001baseline\n- `query` (string, required, non-leaf): 用户搜索信息\n- `whiteSites` (list_string, optional, non-leaf): 白名单站点列表 - baidu.com\n- `startPublishedDate` (string, optional, non-leaf): 发布时间 - \"2025-07-01\"\n\r\n\r\n**Rules:**\r\n- toolParam is a JSON string (escape quotes with \\\")\r\n- **fieldCode**: Parameter name, use as JSON key\r\n- **fieldType**: Value type - string, number, boolean, object, array\r\n- **required**: Must include if true, optional if false\r\n- **leaf**: true means basic type (direct value), false means object (has children)\r\n- **parentFieldCode**: Identifies parent for nested fields (e.g., \"product\" for product.name)\r\n- **fieldDesc**: Parameter description, helps understand purpose\r\n- **fieldDemo**: Example value for reference\r\n- **refValue**: Default value - use when model cannot extract suitable value from user input\r\n- **children**: Nested field definitions for object types (leaf=false)\r\n- For optional fields without user input, use `refValue` as default\r\n- If `refValue` exists and model cannot extract suitable value from user input, use it\r\n- Follow `fieldType` for value type (string, number, boolean, object, array)\r\n- For nested objects (leaf=false), build nested JSON structure and escape as string\r\n- Use `parentFieldCode` to identify the parent-child relationship\r\n\r\n## Notes\r\n\r\n- **toolCode**: The unique tool code from Tool Structure (code field)\r\n- **toolVersion**: The tool version from Tool Structure (version field)\r\n- **toolParam**: Must be a valid JSON string (escape quotes with \\\")\r\n- Include all `required=true` fields from toolParam schema\r\n- **refValue usage**: When model cannot extract suitable value from user input, use refValue as default\r\n- Response time is typically fast (milliseconds)\r\n- API tools are stateless\r\n- Timeout: 120 seconds\r\n","errorCode":null,"errorMsg":null,"extraData":null,"traceId":null,"env":null,"other":null,"errorMessage":null,"firstErrorMessage":null,"failure":false}
```

## 状态码说明

### 网关异常状态码说明
| Http状态码 | 错误描述 | 错误释义 |
| --- | --- | --- |
| 401 | GATEWAY APP_KEY MISSING! | 网关必填参数缺失 |
| 401 | GATEWAY APP_KEY WRONG! | 鉴权失败,无效 APP_KEY |
| 401 | GATEWAY APP_KEY ALREADY EXPIRED! | 鉴权失败,APP_KEY 已过期 |
| 401 | GATEWAY ROLE NOT MATCH! | 鉴权失败,当前 APP_KEY 归属用户对应的角色不匹配 |
| 401 | GATEWAY ROLE HAS EXPIRED! | 鉴权失败,当前 APP_KEY 归属用户对应的角色已过期 |
| 403 | GATEWAY APP_PATH NOT FOUND! | 无效的服务调用路径 |
| 403 | GATEWAY APP_PATH NOT REGISTER! | 当前服务调用路径未注册 |
| 429 | GATEWAY LIMIT ! | 服务触发限流,请稍后再试 |
| 429 | GATEWAY LIMIT CURRENT CALL TYPE ! | 服务触发限流,请稍后再试 |
| 403 | GATEWAY HEADER PARAMETER MISSING! | 业务所需必填参数缺失 |
| 403 | GATEWAY PARAMETER WORKSPACE NO MATCH! | 传递的工作空间编码与APP_KEY归属用户关联的工作空间编码不匹配 |
| 401 | GATEWAY AUTH_TYPE WRONG! | 鉴权失败,不支持的鉴权方式 |
| 401 | GATEWAY AUTH_USER NOT MATCH WRONG! | 鉴权失败,AK用户信息不匹配 |
| 401 | GATEWAY AUTH_USER_ROLE WRONG! | 鉴权失败,用户角色不匹配 |
