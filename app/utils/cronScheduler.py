import threading
from apscheduler.schedulers.background import BackgroundScheduler  # pyright: ignore[reportMissingTypeStubs]
from apscheduler.triggers.cron import CronTrigger  # pyright: ignore[reportMissingTypeStubs]
from apscheduler.job import Job  # pyright: ignore[reportMissingTypeStubs]
import logging
from typing import Callable, TypeVar, ParamSpec

P = ParamSpec('P')
R = TypeVar('R')

# 设置日志
logging.basicConfig()
logging.getLogger('apscheduler').setLevel(logging.ERROR)

class CronScheduler:
    jobs: dict[str, Job] = {}
    job_id_counter: int = 0
    lock: threading.Lock = threading.Lock()
    scheduler: BackgroundScheduler = BackgroundScheduler()
    def __init__(self):
        # self.scheduler = BackgroundScheduler()
        self.scheduler.start()
        self.jobs = {}
        # self.job_id_counter = 0
        # self.lock = threading.Lock()
    
    def add_cron_job(self, func: Callable[P, R], cron_expression: str, job_id: str | None = None, *args: P.args, **kwargs: P.kwargs) -> str:
        """
        添加 cron 任务
        
        Args:
            func: 要执行的函数
            cron_expression: cron 表达式，支持5部分（分 时 日 月 周）或6部分（秒 分 时 日 月 周）
                            例如："*/5 * * * *" 表示每5分钟执行一次（秒默认为0）
                            "0,30 * * * * *" 表示每分钟的0秒和30秒执行
            job_id: 任务ID，如果不提供则自动生成
            *args, **kwargs: 传递给函数的参数
        
        Returns:
            job_id: 任务ID
        """
        try:
            # 解析 cron 表达式
            second, minute, hour, day, month, day_of_week = self._parse_cron_expression(cron_expression)
            
            with self.lock:
                if job_id is None:
                    self.job_id_counter += 1
                    job_id = f"job_{self.job_id_counter}"
                
                # 添加任务到调度器
                job = self.scheduler.add_job(
                    func,
                    trigger=CronTrigger(
                        second=second,
                        minute=minute,
                        hour=hour,
                        day=day,
                        month=month,
                        day_of_week=day_of_week
                    ),
                    args=args,
                    kwargs=kwargs,
                    id=job_id
                )
                
                self.jobs[job_id] = job
                return job_id
                
        except Exception as e:
            print(f"添加任务失败: {e}")
            import traceback
            traceback.print_exc()
            return ''
    
    def _parse_cron_expression(self, cron_expression: str) -> list[str]:
        """解析 cron 表达式"""
        parts = cron_expression.split()
        if len(parts) not in [5, 6]:
            raise ValueError("cron 表达式必须包含5个部分（分 时 日 月 周）或6个部分（秒 分 时 日 月 周）")
        
        return parts if len(parts) == 6 else ['0'] + parts
    
    def remove_job(self, job_id: str) -> bool:
        """移除任务"""
        with self.lock:
            if job_id in self.jobs:
                self.scheduler.remove_job(job_id)
                del self.jobs[job_id]
                print(f"任务 {job_id} 已移除")
                return True
            return False
    
    def list_jobs(self) -> list[str]:
        """列出所有任务"""
        with self.lock:
            return list(self.jobs.keys())
    
    def stop(self):
        """停止调度器"""
        self.scheduler.shutdown()
        print("调度器已停止")

cron_scheduler = CronScheduler()
