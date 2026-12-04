# 应用集成类 / TrekAgent

> 共 14 个接口。来源：百炼专属版 OpenTrek API 文档中心。

---

# 查询单个任务详情

- **分类路径**: 应用集成类 / TrekAgent
- **API Code**: agent.auto.new.open.task.desc
- **唯一编码**: sfm.api.auto-agent.agent.auto.new.open.task.desc
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/task/desc

## 接口说明

taskId参数必填。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| taskId | 任务ID | string | 是 | 4bcaa882-9c54-4b78-9057-54db58591b5b |

## 响应参数

### 返回单个任务详情
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | boolean | 是 | true |
| data | 任务详情 | object | 是 | {"taskId":"xxx","sessionId":"xxx","status":"RUNNING","name":"任务标题","desc":"任务描述"} |
| data.taskId | 任务ID | string | 是 | 4bcaa882-9c54-4b78-9057-54db58591b5b |
| data.sessionId | Agent会话ID | string | 是 | de454297-c547-440f-ae55-057a83a2d121 |
| data.status | 任务状态 | string | 是 | RUNNING |
| data.name | 任务标题 | string | 否 | 任务标题 |
| data.desc | 任务描述 | string | 否 | 任务描述 |
| data.createDate | 创建时间 | string | 否 | 2024-01-01 00:00:00 |
| data.readStatus | 最新状态是否已读 | boolean | 否 | true |
| data.spendSeconds | 耗时（秒） | integer | 否 | 12 |
| data.solutionCode | 解决方案编码 | string | 否 |  |
| data.contextUsage | 上下文使用情况 | object | 否 | {} |
| errorCode | 错误码 | string | 否 |  |
| errorMsg | 错误信息 | string | 否 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/task/desc \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-H 'Content-Type: application/json' \
-d '{
    "taskId": "4bcaa882-9c54-4b78-9057-54db58591b5b"
}'
```

## 响应示例

### 非流式输出
```
{
	"success": true,
	"data": {
		"taskId": "4bcaa882-9c54-4b78-9057-54db58591b5b",
		"sessionId": "de454297-c547-440f-ae55-057a83a2d121",
		"status": "RUNNING",
		"name": "任务标题",
		"desc": "任务描述",
		"createDate": "2024-01-01 00:00:00",
		"readStatus": true,
		"spendSeconds": 12,
		"solutionCode": "",
		"contextUsage": {}
	},
	"errorCode": null,
	"errorMsg": null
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
| 404 | GATEWAY ROUTE URL NOT FOUND! | 无效的目标服务地址 |
| 401 | GATEWAY LIMIT ! | 服务链接已达上限,请稍后再试 |
| 500 | TARGET_SERVICE_ERROR_CONNECTION_REFUSE_EXCEPTION | 目标服务拒绝连接 |
| 500 | TARGET_SERVICE_ERROR_NO_RESPONSE_EXCEPTION | 目标服务无响应 |


---

# 创建连接

- **分类路径**: 应用集成类 / TrekAgent
- **API Code**: agent.auto.new.open.createnewchannel
- **唯一编码**: sfm.api.auto-agent.agent.auto.new.open.createnewchannel
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/createNewChannel

## 接口说明

此接口为SSE流式接口，返回Content-Type为text/event-stream；channelId参数必填，需传入随机UUID。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| channelId | 通道ID | string | 是 | 4bcaa882-9c54-4b78-9057-54db58591b5b |

## 响应参数

### SSE流式输出，每条数据以data:开头
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| data | SSE数据内容 | string | 是 | {"RESULT": "Connection successful"} |

## 请求示例

### curl命令示例
```
curl -X 'POST' http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/createNewChannel \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-H 'Content-Type: application/json' \
-H 'Accept: text/event-stream' \
-d '{
    "channelId": "4bcaa882-9c54-4b78-9057-54db58591b5b"
}'
```

## 响应示例

### SSE流式输出
```
data: {"RESULT": "Connection successful"}

data: {"action":"思考","actionParam":{"type":"thought","position":"pop","content":"..."}}

data: {"RESULT": "<END>"}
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
| 404 | GATEWAY ROUTE URL NOT FOUND! | 无效的目标服务地址 |
| 401 | GATEWAY LIMIT ! | 服务链接已达上限,请稍后再试 |
| 500 | TARGET_SERVICE_ERROR_CONNECTION_REFUSE_EXCEPTION | 目标服务拒绝连接 |
| 500 | TARGET_SERVICE_ERROR_NO_RESPONSE_EXCEPTION | 目标服务无响应 |


---

# 创建session

- **分类路径**: 应用集成类 / TrekAgent
- **API Code**: agent.auto.new.open.session.create
- **唯一编码**: sfm.api.auto-agent.agent.auto.new.open.session.create
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/session/create

## 接口说明

template参数必填；当template为TrekAgent时，relationCode必填。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| template | 方案模板类型 | string | 是 | TrekClaw |
| relationCode | 关联编码 | string | 是 | 关联编码, 格式为[TrekAgent智能体编码]_[TrekAgent智能体版本编码] |
| memoryUserId | 使用记忆的用户ID | string | 是 | 记忆体-用户记忆分区里, 用于区分用户的标识, 与平台用户ID无关, 仅用于记忆体-用户记忆分区里隔离每个用户标识的记忆, 只在该智能体使用记忆体时生效, 传递时会按该字段生成隔离的记忆, 不传递时本会话不会生成用户记忆, 适用于客户需要根据自己的用户系统生成用户记忆的场景 |

## 响应参数

### 返回创建结果，包含任务ID和会话ID
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | boolean | 是 | true |
| data | 返回数据 | object | 是 | {"result":true,"taskId":"xxx","sessionId":"xxx"} |
| data.result | 结果 | boolean | 是 | true |
| data.taskId | 任务ID | string | 是 | 4bcaa882-9c54-4b78-9057-54db58591b5b |
| data.sessionId | 会话ID | string | 是 | de454297-c547-440f-ae55-057a83a2d121 |
| errorCode | 错误码 | string | 否 |  |
| errorMsg | 错误信息 | string | 否 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/session/create \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-H 'Content-Type: application/json' \
-d '{
    "template": "TrekAgent",
    "relationCode": "relationCode123"
}'
```

## 响应示例

### 非流式输出
```
{
	"success": true,
	"data": {
		"result": true,
		"taskId": "4bcaa882-9c54-4b78-9057-54db58591b5b",
		"sessionId": "de454297-c547-440f-ae55-057a83a2d121"
	},
	"errorCode": null,
	"errorMsg": null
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
| 404 | GATEWAY ROUTE URL NOT FOUND! | 无效的目标服务地址 |
| 401 | GATEWAY LIMIT ! | 服务链接已达上限,请稍后再试 |
| 500 | TARGET_SERVICE_ERROR_CONNECTION_REFUSE_EXCEPTION | 目标服务拒绝连接 |
| 500 | TARGET_SERVICE_ERROR_NO_RESPONSE_EXCEPTION | 目标服务无响应 |


---

# 发起一次对话

- **分类路径**: 应用集成类 / TrekAgent
- **API Code**: agent.auto.new.open.run
- **唯一编码**: sfm.api.auto-agent.agent.auto.new.open.run
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/run

## 接口说明

sessionId参数必填；messages参数必填；前端只需传sessionId，taskId由系统自动补充。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| sessionId | 会话ID | string | 是 | de454297-c547-440f-ae55-057a83a2d121 |
| taskId | 任务ID | string | 否 | 4bcaa882-9c54-4b78-9057-54db58591b5b 系统会自动通过sessionId查找 |
| messages | 消息列表 | List<Object> | 是 | [{"content":"帮我订一张明天从上海去苏黎世的机票","role":"user"}] |
| messages.content | 消息内容 | string | 是 | 帮我订一张明天从上海去苏黎世的机票 |
| messages.role | 角色 | string | 否 | user |
| messages.attachments | 附件信息 | List<Object> | 否 | [] |
| messages.attachments.id | 附件ID | string | 否 | 1 |
| messages.attachments.name | 附件名称 | string | 否 | file.pdf |
| messages.attachments.url | 附件地址 | string | 是 | https://example.com/file.pdf |
| messages.attachments.type | 附件类型 | string | 否 | pdf |
| messages.attachments.size | 附件大小 | Long | 否 | 1024 |
| messages.attachments.desc | 附件描述 | string | 否 | 附件描述 |
| messages.metadata | 扩展信息 | Map | 否 | {} |
| messages.data | 数据对象 | JSONObject | 否 | {} |
| channelId | 通道ID | string | 否 | 4bcaa882-9c54-4b78-9057-54db58591b5b |

## 响应参数

### 返回提交结果，实际回答通过SSE连接异步推送
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | boolean | 是 | true |
| data | 返回数据 | string | 否 | "" |
| errorCode | 错误码 | string | 否 |  |
| errorMsg | 错误信息 | string | 否 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/run \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-H 'Content-Type: application/json' \
-d '{
    "sessionId": "de454297-c547-440f-ae55-057a83a2d121",
    "taskId": "4bcaa882-9c54-4b78-9057-54db58591b5b",
    "messages": [{
        "content": "帮我订一张明天从上海去苏黎世的机票",
        "role": "user"
    }],
    "channelId": "4bcaa882-9c54-4b78-9057-54db58591b5b"
}'
```

## 响应示例

### 非流式输出
```
{
	"success": true,
	"data": "",
	"errorCode": null,
	"errorMsg": null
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
| 404 | GATEWAY ROUTE URL NOT FOUND! | 无效的目标服务地址 |
| 401 | GATEWAY LIMIT ! | 服务链接已达上限,请稍后再试 |
| 500 | TARGET_SERVICE_ERROR_CONNECTION_REFUSE_EXCEPTION | 目标服务拒绝连接 |
| 500 | TARGET_SERVICE_ERROR_NO_RESPONSE_EXCEPTION | 目标服务无响应 |


---

# 分页查询历史消息

- **分类路径**: 应用集成类 / TrekAgent
- **API Code**: agent.auto.new.open.pagelistlatestmsg
- **唯一编码**: sfm.api.auto-agent.agent.auto.new.open.pagelistlatestmsg
- **请求方法**: GET
- **调用地址**: http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/pageListLatestMsg

## 接口说明

taskId、pageIndex、pageSize参数必填

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| Content-Type | Content-Type | String | 是 | application/json |

### Query传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| taskId | 任务ID | string | 是 | 4bcaa882-9c54-4b78-9057-54db58591b5b |
| pageIndex | 页码 | integer | 是 | 1 |
| pageSize | 每页记录数 | integer | 是 | 10 |

## 响应参数

### 返回分页查询结果，包含消息列表
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | boolean | 是 | true |
| data | 返回数据 | object | 是 | {"total":100,"pageIndex":1,"pageSize":10,"list":[...]} |
| data.total | 总记录数 | integer | 是 | 100 |
| data.pageIndex | 当前页码 | integer | 是 | 1 |
| data.pageSize | 每页记录数 | integer | 是 | 10 |
| data.list | 消息列表 | List<String> | 是 | [] |
| errorCode | 错误码 | string | 否 |  |
| errorMsg | 错误信息 | string | 否 |  |

## 请求示例

### curl命令示例
```
curl -X 'GET' 'http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/pageListLatestMsg?taskId=4bcaa882-9c54-4b78-9057-54db58591b5b&pageIndex=1&pageSize=10' \
-H 'Authorization: Bearer YOUR_APP_KEY'
```

## 响应示例

### 非流式输出
```
{
	"success": true,
	"data": {
		"total": 100,
		"pageIndex": 1,
		"pageSize": 10,
		"list": ["..."]
	},
	"errorCode": null,
	"errorMsg": null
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
| 404 | GATEWAY ROUTE URL NOT FOUND! | 无效的目标服务地址 |
| 401 | GATEWAY LIMIT ! | 服务链接已达上限,请稍后再试 |
| 500 | TARGET_SERVICE_ERROR_CONNECTION_REFUSE_EXCEPTION | 目标服务拒绝连接 |
| 500 | TARGET_SERVICE_ERROR_NO_RESPONSE_EXCEPTION | 目标服务无响应 |


---

# 更新任务信息

- **分类路径**: 应用集成类 / TrekAgent
- **API Code**: agent.auto.new.open.task.update
- **唯一编码**: sfm.api.auto-agent.agent.auto.new.open.task.update
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/task/update

## 接口说明

taskId参数必填；name、status、readStatus可选，按需传入需要更新的字段。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| taskId | 任务ID | string | 是 | 4bcaa882-9c54-4b78-9057-54db58591b5b |
| name | 任务名称 | string | 否 | 我的任务 |
| status | 任务状态 | string | 否 | RUNNING |
| readStatus | 最新状态是否已读 | boolean | 否 | true |

## 响应参数

### 返回更新结果
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | boolean | 是 | true |
| data | 返回数据 | object | 是 | {"result":true} |
| data.result | 更新结果 | boolean | 是 | true |
| errorCode | 错误码 | string | 否 |  |
| errorMsg | 错误信息 | string | 否 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/task/update \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-H 'Content-Type: application/json' \
-d '{
    "taskId": "4bcaa882-9c54-4b78-9057-54db58591b5b",
    "name": "我的任务",
    "status": "RUNNING",
    "readStatus": true
}'
```

## 响应示例

### 非流式输出
```
{
	"success": true,
	"data": {
		"result": true
	},
	"errorCode": null,
	"errorMsg": null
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
| 404 | GATEWAY ROUTE URL NOT FOUND! | 无效的目标服务地址 |
| 401 | GATEWAY LIMIT ! | 服务链接已达上限,请稍后再试 |
| 500 | TARGET_SERVICE_ERROR_CONNECTION_REFUSE_EXCEPTION | 目标服务拒绝连接 |
| 500 | TARGET_SERVICE_ERROR_NO_RESPONSE_EXCEPTION | 目标服务无响应 |


---

# 获取会话列表

- **分类路径**: 应用集成类 / TrekAgent
- **API Code**: agent.auto.new.open.task.list
- **唯一编码**: sfm.api.auto-agent.agent.auto.new.open.task.list
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/task/list

## 接口说明

pageIndex、pageSize 必填；keyword、status、solutionCode、bizType 可选。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| keyword | 关键字 | string | 否 | 测试 |
| status | 会话状态 | string | 否 | RUNNING |
| solutionCode | 解决方案编码 | string | 否 |  |
| bizType | 业务类型 | string | 否 |  |
| pageIndex | 页码 | integer | 是 | 1 |
| pageSize | 每页记录数 | integer | 是 | 10 |

## 响应参数

### 返回分页结果，包含会话列表
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | boolean | 是 | true |
| data | 返回数据 | object | 是 | {"total":100,"pageIndex":1,"pageSize":10,"list":[...]} |
| data.total | 总记录数 | integer | 是 | 100 |
| data.pageIndex | 当前页码 | integer | 是 | 1 |
| data.pageSize | 每页记录数 | integer | 是 | 10 |
| data.list | 会话列表 | List<Object> | 是 | [{"taskId":"xxx","sessionId":"xxx","status":"RUNNING","name":"会话标题","desc":"会话描述","createDate":"2024-01-01 00:00:00","readStatus":true,"spendSeconds":12,"solutionCode":"xxx","solutionName":"xxx","autoAgentServerName":"xxx","agent":{"code":"xxx","name":"xxx"}}] |
| data.list.taskId | 任务ID | string | 是 | 4bcaa882-9c54-4b78-9057-54db58591b5b |
| data.list.sessionId | Agent会话ID | string | 是 | de454297-c547-440f-ae55-057a83a2d121 |
| data.list.status | 会话状态 | string | 是 | RUNNING |
| data.list.name | 会话标题 | string | 否 | 会话标题 |
| data.list.desc | 会话描述 | string | 否 | 会话描述 |
| data.list.createDate | 创建时间 | string | 否 | 2024-01-01 00:00:00 |
| data.list.readStatus | 最新状态是否已读 | boolean | 否 | true |
| data.list.spendSeconds | 耗时（秒） | integer | 否 | 12 |
| data.list.solutionCode | 解决方案编码 | string | 否 |  |
| data.list.solutionName | 解决方案名称 | string | 否 |  |
| data.list.autoAgentServerName | AutoAgent名称 | string | 否 |  |
| data.list.agent | AutoAgent信息 | object | 否 | {"code":"xxx","name":"xxx"} |
| data.list.agent.code | AutoAgent编码 | string | 否 |  |
| data.list.agent.name | AutoAgent名称 | string | 否 |  |
| errorCode | 错误码 | string | 否 |  |
| errorMsg | 错误信息 | string | 否 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/task/list \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-H 'Content-Type: application/json' \
-d '{
    "keyword": "",
    "status": "",
    "solutionCode": "",
    "bizType": "",
    "pageIndex": 1,
    "pageSize": 10
}'
```

## 响应示例

### 非流式输出
```
{
	"success": true,
	"data": {
		"total": 1,
		"pageIndex": 1,
		"pageSize": 10,
		"list": [
			{
				"taskId": "4bcaa882-9c54-4b78-9057-54db58591b5b",
				"sessionId": "de454297-c547-440f-ae55-057a83a2d121",
				"status": "RUNNING",
				"name": "会话标题",
				"desc": "会话描述",
				"createDate": "2024-01-01 00:00:00",
				"readStatus": true,
				"spendSeconds": 12,
				"solutionCode": "",
				"solutionName": "",
				"autoAgentServerName": "",
				"agent": {"code": "", "name": ""}
			}
		]
	},
	"errorCode": null,
	"errorMsg": null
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
| 404 | GATEWAY ROUTE URL NOT FOUND! | 无效的目标服务地址 |
| 401 | GATEWAY LIMIT ! | 服务链接已达上限,请稍后再试 |
| 500 | TARGET_SERVICE_ERROR_CONNECTION_REFUSE_EXCEPTION | 目标服务拒绝连接 |
| 500 | TARGET_SERVICE_ERROR_NO_RESPONSE_EXCEPTION | 目标服务无响应 |


---

# 获取会话文件树

- **分类路径**: 应用集成类 / TrekAgent
- **API Code**: agent.auto.new.open.files.tree
- **唯一编码**: sfm.api.auto-agent.agent.auto.new.open.files.tree
- **请求方法**: GET
- **调用地址**: http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/files/tree

## 接口说明

sessionId参数必填；depth、parentPath可选。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| Content-Type | Content-Type | String | 是 | application/json |

### Query传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| sessionId | 任务会话ID | string | 是 | de454297-c547-440f-ae55-057a83a2d121 |
| depth | 最大扫描深度 | integer | 否 | 3 |
| parentPath | 父目录路径 | string | 否 | /src |

## 响应参数

### 返回文件树节点列表
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | boolean | 是 | true |
| data | 文件树节点列表 | List<Object> | 是 | [{"id":"xxx","name":"src","type":"folder","path":"/src","children":[]}] |
| data.id | 节点唯一标识（基于路径hash生成） | string | 是 | a1b2c3d4 |
| data.name | 文件/文件夹名称 | string | 是 | App.tsx |
| data.type | 节点类型，file 或 folder | string | 是 | file |
| data.path | 相对路径（以扫描根目录为基准） | string | 是 | /src/App.tsx |
| data.status | 节点状态: normal 或 FileStatusActionEnum 中的 code 值 | string | 否 | normal |
| data.level | 层级深度（根节点为0） | integer | 否 | 1 |
| data.parentId | 父节点ID | string | 否 | root |
| data.isExpanded | 文件夹是否展开（仅folder有效） | boolean | 否 | false |
| data.extension | 文件扩展名（仅file有效） | string | 否 | tsx |
| data.children | 子节点列表（仅folder有效） | List<Object> | 否 | [] |
| data.enableDownload | 是否允许下载 | boolean | 否 | true |
| errorCode | 错误码 | string | 否 |  |
| errorMsg | 错误信息 | string | 否 |  |

## 请求示例

### curl命令示例
```
curl -X 'GET' 'http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/files/tree?sessionId=de454297-c547-440f-ae55-057a83a2d121&depth=3&parentPath=/src' \
-H 'Authorization: Bearer YOUR_APP_KEY'
```

## 响应示例

### 非流式输出
```
{
	"success": true,
	"data": [{
		"id": "a1b2c3d4",
		"name": "src",
		"type": "folder",
		"path": "/src",
		"level": 1,
		"parentId": "root",
		"isExpanded": false,
		"children": [],
		"enableDownload": true
	}],
	"errorCode": null,
	"errorMsg": null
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
| 404 | GATEWAY ROUTE URL NOT FOUND! | 无效的目标服务地址 |
| 401 | GATEWAY LIMIT ! | 服务链接已达上限,请稍后再试 |
| 500 | TARGET_SERVICE_ERROR_CONNECTION_REFUSE_EXCEPTION | 目标服务拒绝连接 |
| 500 | TARGET_SERVICE_ERROR_NO_RESPONSE_EXCEPTION | 目标服务无响应 |


---

# 获取文件下载链接

- **分类路径**: 应用集成类 / TrekAgent
- **API Code**: agent.auto.new.open.files.download
- **唯一编码**: sfm.api.auto-agent.agent.auto.new.open.files.download
- **请求方法**: GET
- **调用地址**: http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/files/download

## 接口说明

sessionId、path参数必填。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| Content-Type | Content-Type | String | 是 | application/json |

### Query传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| sessionId | 任务会话ID | string | 是 | de454297-c547-440f-ae55-057a83a2d121 |
| path | 文件相对路径 | string | 是 | /src/App.tsx |

## 响应参数

### 返回预签名下载URL
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | boolean | 是 | true |
| data | 预签名下载URL | string | 是 | https://oss.example.com/xxx?Expires=...&Signature=... |
| errorCode | 错误码 | string | 否 |  |
| errorMsg | 错误信息 | string | 否 |  |

## 请求示例

### curl命令示例
```
curl -X 'GET' 'http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/files/download?sessionId=de454297-c547-440f-ae55-057a83a2d121&path=/src/App.tsx' \
-H 'Authorization: Bearer YOUR_APP_KEY'
```

## 响应示例

### 非流式输出
```
{
	"success": true,
	"data": "https://oss.example.com/xxx?Expires=1700000000&Signature=abc",
	"errorCode": null,
	"errorMsg": null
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
| 404 | GATEWAY ROUTE URL NOT FOUND! | 无效的目标服务地址 |
| 401 | GATEWAY LIMIT ! | 服务链接已达上限,请稍后再试 |
| 500 | TARGET_SERVICE_ERROR_CONNECTION_REFUSE_EXCEPTION | 目标服务拒绝连接 |
| 500 | TARGET_SERVICE_ERROR_NO_RESPONSE_EXCEPTION | 目标服务无响应 |


---

# 切换至指定session

- **分类路径**: 应用集成类 / TrekAgent
- **API Code**: agent.auto.new.open.changetask
- **唯一编码**: sfm.api.auto-agent.agent.auto.new.open.changetask
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/changeTask

## 接口说明

taskId参数必填；channelId参数必填。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| taskId | 目标任务ID | string | 是 | 4bcaa882-9c54-4b78-9057-54db58591b5b |
| channelId | 通道ID | string | 是 | 4bcaa882-9c54-4b78-9057-54db58591b5b |

## 响应参数

### 返回切换后的任务信息
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | boolean | 是 | true |
| data | 返回数据 | object | 是 | {"result":true,"taskId":"xxx","sessionId":"xxx"} |
| data.result | 结果 | boolean | 是 | true |
| data.taskId | 任务ID | string | 是 | 4bcaa882-9c54-4b78-9057-54db58591b5b |
| data.sessionId | 会话ID | string | 是 | de454297-c547-440f-ae55-057a83a2d121 |
| errorCode | 错误码 | string | 否 |  |
| errorMsg | 错误信息 | string | 否 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/changeTask \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-H 'Content-Type: application/json' \
-d '{
    "taskId": "4bcaa882-9c54-4b78-9057-54db58591b5b",
    "channelId": "4bcaa882-9c54-4b78-9057-54db58591b5b"
}'
```

## 响应示例

### 非流式输出
```
{
	"success": true,
	"data": {
		"result": true,
		"taskId": "4bcaa882-9c54-4b78-9057-54db58591b5b",
		"sessionId": "de454297-c547-440f-ae55-057a83a2d121"
	},
	"errorCode": null,
	"errorMsg": null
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
| 404 | GATEWAY ROUTE URL NOT FOUND! | 无效的目标服务地址 |
| 401 | GATEWAY LIMIT ! | 服务链接已达上限,请稍后再试 |
| 500 | TARGET_SERVICE_ERROR_CONNECTION_REFUSE_EXCEPTION | 目标服务拒绝连接 |
| 500 | TARGET_SERVICE_ERROR_NO_RESPONSE_EXCEPTION | 目标服务无响应 |


---

# 删除任务

- **分类路径**: 应用集成类 / TrekAgent
- **API Code**: agent.auto.new.open.task.delete
- **唯一编码**: sfm.api.auto-agent.agent.auto.new.open.task.delete
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/task/delete

## 接口说明

taskId参数必填。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| taskId | 任务ID | string | 是 | 4bcaa882-9c54-4b78-9057-54db58591b5b |

## 响应参数

### 返回删除结果
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | boolean | 是 | true |
| data | 返回数据 | object | 是 | {"result":true} |
| data.result | 删除结果 | boolean | 是 | true |
| errorCode | 错误码 | string | 否 |  |
| errorMsg | 错误信息 | string | 否 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/task/delete \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-H 'Content-Type: application/json' \
-d '{
    "taskId": "4bcaa882-9c54-4b78-9057-54db58591b5b"
}'
```

## 响应示例

### 非流式输出
```
{
	"success": true,
	"data": {
		"result": true
	},
	"errorCode": null,
	"errorMsg": null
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
| 404 | GATEWAY ROUTE URL NOT FOUND! | 无效的目标服务地址 |
| 401 | GATEWAY LIMIT ! | 服务链接已达上限,请稍后再试 |
| 500 | TARGET_SERVICE_ERROR_CONNECTION_REFUSE_EXCEPTION | 目标服务拒绝连接 |
| 500 | TARGET_SERVICE_ERROR_NO_RESPONSE_EXCEPTION | 目标服务无响应 |


---

# 刷新channel心跳

- **分类路径**: 应用集成类 / TrekAgent
- **API Code**: agent.auto.new.open.channelrefresh
- **唯一编码**: sfm.api.auto-agent.agent.auto.new.open.channelrefresh
- **请求方法**: GET
- **调用地址**: http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/channelRefresh

## 接口说明

channelId 参数必填，需与 createNewChannel 使用的 channelId 一致。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| Content-Type | Content-Type | String | 是 | application/json |

### Query传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| channelId | 通道ID | string | 是 | 4bcaa882-9c54-4b78-9057-54db58591b5b |

## 响应参数

### 返回刷新结果
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | boolean | 是 | true |
| data | 返回数据 | boolean | 是 | true |
| errorCode | 错误码 | string | 否 |  |
| errorMsg | 错误信息 | string | 否 |  |

## 请求示例

### curl命令示例
```
curl -X 'GET' 'http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/channelRefresh?channelId=4bcaa882-9c54-4b78-9057-54db58591b5b' \
-H 'Authorization: Bearer YOUR_APP_KEY'
```

## 响应示例

### 非流式输出
```
{
	"success": true,
	"data": true,
	"errorCode": null,
	"errorMsg": null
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
| 404 | GATEWAY ROUTE URL NOT FOUND! | 无效的目标服务地址 |
| 401 | GATEWAY LIMIT ! | 服务链接已达上限,请稍后再试 |
| 500 | TARGET_SERVICE_ERROR_CONNECTION_REFUSE_EXCEPTION | 目标服务拒绝连接 |
| 500 | TARGET_SERVICE_ERROR_NO_RESPONSE_EXCEPTION | 目标服务无响应 |


---

# 停止当前对话

- **分类路径**: 应用集成类 / TrekAgent
- **API Code**: agent.auto.new.open.stop
- **唯一编码**: sfm.api.auto-agent.agent.auto.new.open.stop
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/stop

## 接口说明

sessionId参数必填。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| sessionId | 会话ID | string | 是 | de454297-c547-440f-ae55-057a83a2d121 |

## 响应参数

### 返回停止结果
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | boolean | 是 | true |
| data | 返回数据 | boolean | 是 | true |
| errorCode | 错误码 | string | 否 |  |
| errorMsg | 错误信息 | string | 否 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/stop \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-H 'Content-Type: application/json' \
-d '{
    "sessionId": "de454297-c547-440f-ae55-057a83a2d121"
}'
```

## 响应示例

### 非流式输出
```
{
	"success": true,
	"data": true,
	"errorCode": null,
	"errorMsg": null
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
| 404 | GATEWAY ROUTE URL NOT FOUND! | 无效的目标服务地址 |
| 401 | GATEWAY LIMIT ! | 服务链接已达上限,请稍后再试 |
| 500 | TARGET_SERVICE_ERROR_CONNECTION_REFUSE_EXCEPTION | 目标服务拒绝连接 |
| 500 | TARGET_SERVICE_ERROR_NO_RESPONSE_EXCEPTION | 目标服务无响应 |


---

# 统计任务状态

- **分类路径**: 应用集成类 / TrekAgent
- **API Code**: agent.auto.new.open.task.statistic
- **唯一编码**: sfm.api.auto-agent.agent.auto.new.open.task.statistic
- **请求方法**: POST
- **调用地址**: http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/task/statistic

## 接口说明

solutionCode、digitalCode参数可选，用于筛选特定方案或业务下的任务统计。

## 请求参数

### Header传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| Authorization | APP_KEY | String | 是 | Bearer YOUR_APP_KEY |
| Content-Type | Content-Type | String | 是 | application/json |

### Body传参
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| solutionCode | 方案编码 | string | 否 | solution-abc123 |
| digitalCode | 数字人编码 | string | 否 | digital-001 |

## 响应参数

### 返回各状态任务统计数据
| 字段 | 说明 | 类型 | 必填 | 示例 |
| --- | --- | --- | --- | --- |
| success | 是否成功 | boolean | 是 | true |
| data | 统计数据 | object | 是 | {} |
| data.reasoningQuantity | 推理中任务数 | integer | 是 | 5 |
| data.completedQuantity | 已完成任务数 | integer | 是 | 20 |
| data.failedQuantity | 失败任务数 | integer | 是 | 2 |
| data.cancelQuantity | 已取消任务数 | integer | 是 | 1 |
| data.intentionClarificationQuantity | 意图澄清任务数 | integer | 是 | 3 |
| data.unreadReasoningQuantity | 未读推理中任务数 | integer | 是 | 2 |
| data.unreadCompletedQuantity | 未读已完成任务数 | integer | 是 | 5 |
| data.unreadFailedQuantity | 未读失败任务数 | integer | 是 | 1 |
| data.unreadIntentionClarificationQuantity | 未读意图澄清任务数 | integer | 是 | 0 |
| data.recentSevenDaysTotalCount | 近7天总任务数 | integer | 是 | 50 |
| data.recentSevenDaysFailedCount | 近7天失败任务数 | integer | 是 | 3 |
| data.recentSevenDaysFailureRate | 近7天失败率 | number | 是 | 0.06 |
| data.recentThirtyDaysTotalCount | 近30天总任务数 | integer | 是 | 200 |
| data.recentThirtyDaysFailedCount | 近30天失败任务数 | integer | 是 | 10 |
| data.recentThirtyDaysFailureRate | 近30天失败率 | number | 是 | 0.05 |
| errorCode | 错误码 | string | 否 |  |
| errorMsg | 错误信息 | string | 否 |  |

## 请求示例

### curl命令示例
```
curl -X 'POST' http://10.128.203.200:80/sfm-agent-studio/sfm-api-gateway/gateway/agent/auto/new/open/task/statistic \
-H 'Authorization: Bearer YOUR_APP_KEY' \
-H 'Content-Type: application/json' \
-d '{
    "solutionCode": "solution-abc123",
    "digitalCode": "digital-001"
}'
```

## 响应示例

### 非流式输出
```
{
	"success": true,
	"data": {
		"reasoningQuantity": 5,
		"completedQuantity": 20,
		"failedQuantity": 2,
		"cancelQuantity": 1,
		"intentionClarificationQuantity": 3,
		"unreadReasoningQuantity": 2,
		"unreadCompletedQuantity": 5,
		"unreadFailedQuantity": 1,
		"unreadIntentionClarificationQuantity": 0,
		"recentSevenDaysTotalCount": 50,
		"recentSevenDaysFailedCount": 3,
		"recentSevenDaysFailureRate": 0.06,
		"recentThirtyDaysTotalCount": 200,
		"recentThirtyDaysFailedCount": 10,
		"recentThirtyDaysFailureRate": 0.05
	},
	"errorCode": null,
	"errorMsg": null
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
| 404 | GATEWAY ROUTE URL NOT FOUND! | 无效的目标服务地址 |
| 401 | GATEWAY LIMIT ! | 服务链接已达上限,请稍后再试 |
| 500 | TARGET_SERVICE_ERROR_CONNECTION_REFUSE_EXCEPTION | 目标服务拒绝连接 |
| 500 | TARGET_SERVICE_ERROR_NO_RESPONSE_EXCEPTION | 目标服务无响应 |
