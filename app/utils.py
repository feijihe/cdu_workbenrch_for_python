import asyncio
from app.models.PID import PID

async def async_scheduler(task_function, interval=1.0, once=False):
    """
    异步任务调度器，每秒执行传入的函数
    
    参数:
    task_function: 要执行的异步或同步函数
    interval: 执行间隔（秒），默认为1秒
    once: 是否只执行一次，默认为False
    
    返回:
    asyncio.Task: 任务对象，可用于取消任务
    
    用法示例:
    >>> async def my_task():
    >>>     print("Task executed")
    >>> 
    >>> task = async_scheduler(my_task, once=True)
    >>> # 稍后取消任务
    >>> task.cancel()
    """
    async def schedule_task():
        while True:
            try:
                if asyncio.iscoroutinefunction(task_function):
                    # 执行异步函数
                    await task_function()
                else:
                    # 执行同步函数
                    task_function()
                if once:
                    break
            except Exception as e:
                import traceback
                traceback.print_exc()
                print(f"异步任务执行错误: {e}")
            
            # 等待指定间隔
            await asyncio.sleep(interval)
    
    # 创建并启动任务
    task = asyncio.create_task(schedule_task())
    return task

def run_async_scheduler(func, *args, **kwargs):
    """
    运行异步任务调度器
    
    参数:
    func: 要执行的异步函数
    *args: 传递给异步函数的参数
    """
    try:
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        # 在新的事件循环中运行异步任务
        loop.run_until_complete(func(*args, **kwargs))
        # 保持事件循环运行
        loop.run_forever()
    except Exception as e:
        print(f"异步调度器运行错误: {e}")
    finally:
        loop.close()

def unit_convert(value, unit):
    if unit == "S":
        return value * 1000
    elif unit == "MS":
        return value

pid_dict: dict[str, PID] = {}

def get_pid_object(config, name: str, target_value):
    pid = pid_dict.get(name, None)
    option = {
        "Kp": config["Kp"],
        "Ki": config["Ki"],
        "Kd": config["Kd"],
        "Dt": unit_convert(config['Dt']['value'], config['Dt']['unit']),
        "taget_value": target_value,
    }

    if pid is not None:
        pid.change_option(option)
        return pid

    pid_dict[name] = PID(option)

    return pid_dict[name]

