import os
from datetime import datetime
import json
from typing import Any

from fastapi import FastAPI
from pydantic.v1 import BaseModel
from starlette.responses import FileResponse
from starlette.staticfiles import StaticFiles
# 创建一个 FastAPI 应用实例
app = FastAPI()

# 挂载静态文件的存放目录，任何以/static开头的路径都会交给StaticFiles处理去static目录下查找文件，name为API中使用的名字
app.mount("/static", StaticFiles(directory="static"), name="static")

# 创建会话存放的目录
if not os.path.exists("sessions"):
    os.mkdir("sessions")

# 生成会话标识
def generate_session_id():
    return datetime.now().strftime("%Y-%m-%d_%H-%M-%S")

class Item(BaseModel):
    code: int
    messages: str
    data: Any

@app.get("/")
def root():
    return FileResponse("static/index.html")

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
    return {"code": 200, "messages": "创建会话成功", "data": session_id}



if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="127.0.0.1", port=8000)
