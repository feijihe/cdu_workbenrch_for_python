## ControlMode

**@property**
 - `plugin_manager` 插件管理器， `PluginManager` 类型
 - `pid_controllers` PID控制器, `{[key]: PIDController}`
 - `_task` 当前执行的任务, `Task` 类型
 - `mode_handlers` 模式处理函数, `{[key]: function}`
 - `current_mode` 当前模式, `int` 类型

**@method**
 - `set_plugin_manager` 设置插件管理器
 - `set_pid_controllers` 设置PID控制器
 - `get_current_mode` 获取当前模式
 - `set_current_mode` 设置当前模式
 - `_cancel_task` 取消任务

## PluginManager

**@property**
 - `plugin_dict` 插件列表, `{[key]: Plugin}`
 - `get_plugin` 获取插件
 - `computed_sensors` 计算传感器列表, `{[key]: Dict[str, Dict]]}`
 - `data` 插件数据, `{[key]: number}`

**@method**
 - `init_plugins` 初始化插件
 - `register_plugin` 注册插件
 - `get_plugin_by_name` 通过插件名称获取插件
 - `get_plugin_by_index` 通过插件索引获取插件
 - `update_plugin_data` 更新插件数据
 - `get_all_plugin_data` 获取所有插件数据
 - `get_all_sensor_data` 获取所有传感器数据（包含计算传感器）
 - `check_plugin_can_write` 检查插件是否可以写入
 - `get_all_component_state` 获取所有组件状态
 - `register_finish` 注册任务完成回调函数, 目前负责把所有数据保存到文件
 - `_update_config` 更新插件配置，更新所有插件的读写地址
 - `_update_merge_config` 更新合并插件配置，主要用于合并不同插件的连续地址
 - `_get_read_result` 获取所有插件的读取结果
 - `system_run` 系统运行，主要负责开起插件运行
 - `system_stop` 系统停止，主要负责关闭插件运行
 - `get_computed_sensors` 获取所有计算传感器数据
 - `_save_data_2_file` 保存数据到文件


## Plugin

**@property**
 - `name` 插件名称, `str` 类型
 - `index` 插件索引, `int` 类型, 用于计算触摸屏的映射地址
 - `can_write` 插件是否可以写入, `bool` 类型
 - `config` 插件配置, `{device: Record<str, Any>, defaults: Record<str, Any>}` 类型
 - `data` 插件数据, `Dict[str, number]` 类型
 - `computed_sensors` 计算传感器列表, `Dict[str, Dict[str, number]]` 类型


**@method**
 - `_update_config` 更新插件配置
 - `_update_merge_config` 更新合并插件配置
 - `_get_read_result` 获取插件读取结果
 - `_save_data_2_file` 保存插件数据到文件
