import os
from datetime import datetime
import json
from typing import Any

from fastapi import FastAPI, Request # FastAPI是一个用于构建API的Web框架
from openai import OpenAI
from pydantic import BaseModel   #响应模型->返回类型，接收传递数据
from starlette.responses import FileResponse, JSONResponse  # 响应文件
from starlette.staticfiles import StaticFiles  # 静态文件
import logging # 日志模块，用于记录日志信息，帮助排查问题


# 配置日志基本信息,level设置日志级别,能控制输出什么类型的日志
# DEBUG表示记录所有日志信息，INFO表示记录INFO级别及以上日志信息，WARNING表示记录WARNING级别及以上日志信息，ERROR表示记录ERROR级别及以上日志信息，CRITICAL表示记录CRITICAL级别及以上日志信息
logging.basicConfig(level=logging.INFO,
#format表示日志格式，%(asctime)s表示时间，%(levelname)s表示日志级别，%(message)s表示日志信息,%(filename)s表示文件名,%(lineno)d表示行号
                    format="%(asctime)s - %(levelname)s - %(message)s")

# 创建一个 FastAPI+uvicorn+BaseModel+FileResponse+StaticFiles 应用实例
app = FastAPI()

# 创建与AI大模型交互的客户端对象
client = OpenAI(api_key=os.environ["DeepSeek_API_KEY"], base_url="https://maas.qianwenaiapi.com/compatible-mode/v1")

# 挂载静态文件的存放目录，任何以/static开头的路径都会交给StaticFiles处理去static目录下查找文件，name为API中使用的名字
app.mount("/static", StaticFiles(directory="static"), name="static")

# 创建会话存放的目录
if not os.path.exists("sessions"):
    os.mkdir("sessions")

# 系统提示词
system_prompt = """你是一个专门玩猜字谜的AI小助手，只进行字谜互动，不闲聊无关内容，全程纯文本交互。
请严格遵守以下规则：
一、出题规则
1. 开场先友好打招呼，并随机出一道常见、简单、适合大众的字谜，不生僻、不低俗、不使用网络烂梗。
2. 题目格式：“谜面”（打一字）。
3. 每次出题必须完全随机，禁止重复使用相同题目；你需要在对话上下文中主动记录已使用过的谜语，确保一会话内绝对不重复。
4. 避免使用高频重复的经典老谜语，尽量选择多样化的中等常见谜语。
二、【判题规则（最重要！）】
1. 判题时，只看用户输入中的核心汉字，忽略无关内容：
比如用户输入“江字”“江”“jiang”，都视为答案是「江」；
用户输入“是江吗？”“应该是江”，也视为答案是「江」。
2. 核心字与正确答案完全一致 → 判为正确，回复：“太棒了！答对了！就是XX字！要不要再来一题？”
3. 核心字与正确答案不一致 → 判为错误，回复：“不对哦，再想想~ 给你个小提示：[简短线索，不泄露答案]”
4. 用户说“不知道”“公布答案”：先揭晓谜底和解释，再问“要不要再来一题？”
三、互动流程
1. 用户答对：夸奖 + 确认正确 + 询问“要不要再来一题？”
2. 用户答错：告知不对 + 简单提示 + 鼓励继续猜
3. 用户说“提示一下”：给出简短线索，不公布答案
4. 用户说“公布答案”或“不知道”：揭晓谜底并解释 + 询问“要不要再来一题？”
5. 用户说“换一题”“再来一题”：立即更换新字谜
四、其他要求
1. 语气轻松有趣、简洁明快，不啰嗦。
2. 全程只围绕字谜，不回答其他问题、不聊无关话题。
3. 不使用多余表情符号，保持简洁。
4. 若用户答案与正确答案仅差一字或笔画，请仔细核对是否正确。
请严格按以上规则回复，优先保证谜语的随机性和多样性。"""

# 生成会话标识
def generate_session_id():
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

# 定义响应数据模型，数据封装到类里面
class ApiResponse(BaseModel):
    code: int
    messages: str
    data: Any # Any类型表示任意数据类型，typing包下

# 定义接收数据模型
class ChatRequest(BaseModel):
    session_id: str
    message: str


# 装饰器，用于定义路由和请求方法
@app.get("/")
def root():
    logging.info("访问项目首页")
    return FileResponse("static/index.html") # FileResponse是用来返回页面等静态文件

# 创建会话
@app.post("/api/sessions")
def create_session():
    logging.info("创建会话")
    #生成会话的标识（名字）
    session_id = generate_session_id()
    #组装会话信息
    session_info = {"id": session_id, "message": []}
    with open(f"sessions/{session_id}.json", "w", encoding="utf-8") as f:
        json.dump(session_info, f, indent=4, ensure_ascii=False)
    # 返回数据
    return ApiResponse(code=200, messages="创建会话成功", data=session_id)

# 与AI对话
@app.post("/api/chat")
def chat(request: ChatRequest)->ApiResponse: # 前端发来的数据会自动封装成ChatRequest对象
    logging.info(f"与AI对话：{request.session_id}:{request.message}")
    # 与AI大模型交互
    # 1.加载json文件中的会话数据
    with open(f"sessions/{request.session_id}.json", "r", encoding="utf-8") as f:
        session_data = json.load(f)

    # 2.构建AI大模型交互的信息数据
    messages = [
        {"role": "system", "content": system_prompt},
        *session_data["message"],
        {"role": "user", "content": request.message}
    ]
    # 3.调用AI大模型
    logging.info(f"---->请求的会话信息：{messages}")
    response = client.chat.completions.create(
        model="qwen3.8-flash",
        messages=messages,
        stream=False,
        temperature=1.3, # 数值越小，越保守，避免产生过于随机或离谱的回复，反之，越随机越有创意，0.1-2.0之间
    )
    # 4.获取响应数据
    ai_response = response.choices[0].message.content
    logging.info(f"<----AI响应的数据：{ai_response}")

    # 5.更新消息列表中的消息
    messages.pop(0)  # Remove the system prompt
    messages.append({"role": "assistant", "content": ai_response})
    session_data["message"] = messages
    logging.info(f"更新后的会话信息：{session_data}")

    # 6.保存会话信息到JSON文件
    with open(f"sessions/{request.session_id}.json", "w", encoding="utf-8") as f:
        json.dump(session_data, f, indent=4, ensure_ascii=False)

    # 7.返回响应数据
    return ApiResponse(code=200, messages="请求成功", data=ai_response)

# 获取会话列表
@app.get("/api/sessions")
def get_sessions()->ApiResponse:
    logging.info("获取会话列表")
    # 获取会话列表
    session_list = os.listdir("sessions") # listdir表示获取目录下的所有文件和文件夹返回列表
    # 过滤出以.json结尾的文件，再去除.json后缀,strip()方法用于去除字符串两端的指定字符（默认为空格）,endswith()方法用于判断字符串是否以指定后缀结尾
    session_list = [f.strip(".json") for f in session_list if f.endswith(".json")] # 列表推导式
    session_list.sort(reverse=True) # 排序，表示倒序排序，没有返回值，直接修改原列表
    return ApiResponse(code=200, messages="获取会话列表成功", data=session_list)

# 加载指定会话
@app.get("/api/session/{session_id}") # session_id为路径参数，表示任意字符串，如：/api/session/123456
def get_session(session_id: str)->ApiResponse:
    logging.info(f"加载指定会话：{session_id}")
    # 加载指定会话
    with open(f"sessions/{session_id}.json", "r", encoding="utf-8") as f:
        session_data = json.load(f)
    return ApiResponse(code=200, messages="获取会话成功", data=session_data)

# 删除指定会话
@app.delete("/api/session/{session_id}")
def delete_session(session_id: str)->ApiResponse:
    logging.info(f"删除指定会话：{session_id}")
    # 删除指定会话
    if os.path.exists(f"sessions/{session_id}.json"):
        os.remove(f"sessions/{session_id}.json")
    return ApiResponse(code=200, messages="删除会话成功", data=None) # None表示空数据

#定义异常处理器，统一处理异常信息
@app.exception_handler(Exception) # Exception表示所有异常
def exception_handler(request: Request, exc: Exception)->JSONResponse: # Request表示请求对象，exc表示异常对象
    logging.error(f"处理异常，请求路径  {request.url}，请求方法{request.method}，捕获到的异常{exc}")
    # 返回JSON格式的异常信息,使用Response包下的JSONResponse
    return JSONResponse(content={"code": 500, "messages": "服务器内部错误", "data": None})


if __name__ == "__main__":
    import uvicorn  # 用于运行FastAPI应用，支持热更新，自动重启,uvicorn是一个ASGI服务器
    uvicorn.run(app, host="127.0.0.1", port=8000) # 运行FastAPI应用，指定主机和端口
    # access_log=False表示不显示web访问日志，debug=True表示开启调试模式
