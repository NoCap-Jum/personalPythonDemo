import os
from datetime import datetime
import json
from typing import Any

from fastapi import FastAPI
from openai import OpenAI
from pydantic.v1 import BaseModel   #响应模型->返回类型，接收传递数据
from starlette.responses import FileResponse  # 响应文件
from starlette.staticfiles import StaticFiles  # 静态文件
# 创建一个 FastAPI 应用实例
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



@app.get("/")
def root():
    return FileResponse("static/index.html") # FileResponse是用来返回页面等静态文件

# 创建会话
@app.post("/api/sessions")
def create_session():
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
def chat(request: ChatRequest): # 前端发来的数据会自动封装成ChatRequest对象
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
    response = client.chat.completions.create(
        model="qwen3.8-flash",
        messages=messages,
        stream=False,
        temperature=1.5, # 数值越小，越保守，避免产生过于随机或离谱的回复，反之，越随机越有创意，0.1-2.0之间
    )
    # 4.获取响应数据
    ai_response = response.choices[0].message.content
    # 5.更新消息列表中的消息
    messages.pop(0)  # Remove the system prompt
    messages.append({"role": "user", "content": request.message})
    session_data["message"] = messages
    # 6.保存会话信息到JSON文件
    with open(f"sessions/{request.session_id}.json", "w", encoding="utf-8") as f:
        json.dump(session_data, f, indent=4, ensure_ascii=False)
    # 7.返回响应数据
    return ApiResponse(code=200, messages="请求成功", data=ai_response)


if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
