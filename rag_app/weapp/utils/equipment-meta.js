// 设备数据库的表名与字段中文名，供设备数据中心与数据总览共用
const CORE_TABLES = [
  { key: 'equipment', title: '设备台账' },
  { key: 'equipment_parameters', title: '设备参数' },
  { key: 'alarm_events', title: '报警记录' },
  { key: 'fault_events', title: '故障记录' },
  { key: 'maintenance_records', title: '检修记录' },
];

// 按分系统组织的型号故障知识表（云端新增，结构一致）
const SYSTEM_TABLES = [
  { key: 'sys_host', title: '主机系统' },
  { key: 'sys_electric', title: '电气系统' },
  { key: 'sys_hydraulic', title: '液压系统' },
  { key: 'sys_steering', title: '操舵系统' },
  { key: 'sys_pneumatic', title: '气动系统' },
  { key: 'sys_cooling', title: '冷却与泵组' },
  { key: 'sys_fuel', title: '燃油系统' },
  { key: 'sys_monitor', title: '监测报警' },
];

const ALL_TABLES = CORE_TABLES.concat(SYSTEM_TABLES);

const FIELD_LABELS = {
  id: '序号', code: '设备编号', name: '名称', category: '类型', model: '型号', manufacturer: '厂家',
  location: '位置', commissioned_on: '投用日期', notes: '备注', equipment_id: '设备ID',
  equipment_code: '设备编号', equipment_name: '设备名称', value: '数值', unit: '单位', updated_at: '更新时间',
  record_id: '记录编号', occurred_at: '发生时间', alarm_code: '报警代码', severity: '严重度',
  description: '说明', resolved_at: '解除时间', fault_code: '故障代码', performed_at: '检修时间',
  maintenance_type: '检修类型', technician: '检修人员', next_due_at: '下次检修时间',
  component: '部件', model_aliases: '型号别名', year_from: '起始年份', year_to: '截止年份',
  symptom: '典型问题', cause: '可能原因', action: '处置措施', spare_part: '需备件',
  interval_hours: '建议检修间隔(h)', source: '资料出处', system_code: '系统代号',
  system_label: '所属系统', system_name: '系统名称',
};

const REQUIRED = {
  equipment: ['code', 'name'],
  equipment_parameters: ['equipment_code', 'name', 'value'],
  alarm_events: ['record_id', 'equipment_code', 'occurred_at'],
  fault_events: ['record_id', 'equipment_code', 'occurred_at'],
  maintenance_records: ['record_id', 'equipment_code', 'performed_at'],
};
SYSTEM_TABLES.forEach(table => { REQUIRED[table.key] = ['component', 'symptom']; });

module.exports = { CORE_TABLES, SYSTEM_TABLES, ALL_TABLES, FIELD_LABELS, REQUIRED };
