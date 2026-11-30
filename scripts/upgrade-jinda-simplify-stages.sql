-- 津达简化流程（2026-11-30）：研发阶段 6 → 4。
-- 用户（连接器+线束）：立项 → 设计与BOM → 打样与验证测试 → 量产导入与归档。
--
-- 三步：
--   1) 租户阶段模板（ck_stage_template，新建系列从此取默认）：6 旧 → 4 新
--   2) 现有系列/型号的阶段实例（ck_stage）：按 owner 建 4 新阶段，重映射所有引用，删 6 旧
--      旧 → 新映射：概念+计划 → 立项；开发 → 设计与BOM；验证 → 打样与验证测试；发布+生命周期管理 → 量产导入与归档
--   3) 方法论实例的 stage_key（交付件/门/评审/规则，能力已关但数据保持一致）
--
-- 幂等：新阶段按 owner+code 判存在跳过；引用重映射可重复执行（第二次已无旧 oid 可映射）。
-- 注：ck_stage 无外键（smoke 注释确认），folder 的 stage_oid 一并重映射后旧阶段可安全删除。

-- ============ 1) 租户阶段模板 ============
DELETE FROM ck_stage_template
WHERE tenant_oid = 'f91b1946-f4cc-44ff-a32e-46fb184ee109'
  AND industry = 'IPD'
  AND code IN ('IPD_CONCEPT','IPD_PLAN','IPD_DEVELOP','IPD_VERIFY','IPD_RELEASE','IPD_LIFECYCLE');

INSERT INTO ck_stage_template (oid, industry, managed_object_types, code, name, description, icon, color, sort_order, default_folders, tenant_oid, creator, updater)
SELECT gen_random_uuid(), 'IPD', '["FUNCTIONAL","DOCUMENT","ENG_DOCUMENT"]', v.code, v.name, '', v.icon, v.color, v.sort_order, v.folders,
       'f91b1946-f4cc-44ff-a32e-46fb184ee109', 'upgrade-jinda-simplify-stages', 'upgrade-jinda-simplify-stages'
FROM (VALUES
  ('JD_KICKOFF',      '立项',           'FlagOutlined',       '#1677ff', 1::int, '["立项资料","需求规格"]'),
  ('JD_DESIGN_BOM',   '设计与BOM',      'ProjectOutlined',    '#13c2c2', 2::int, '["图纸","规格书","BOM"]'),
  ('JD_SAMPLE_VERIFY','打样与验证测试', 'ExperimentOutlined', '#52c41a', 3::int, '["打样资料","测试报告"]'),
  ('JD_MP_ARCHIVE',   '量产导入与归档', 'InboxOutlined',      '#eb2f96', 4::int, '["量产资料","归档资料"]')
) AS v(code, name, icon, color, sort_order, folders)
WHERE NOT EXISTS (
  SELECT 1 FROM ck_stage_template x
  WHERE x.tenant_oid = 'f91b1946-f4cc-44ff-a32e-46fb184ee109' AND x.code = v.code
);

-- ============ 2) 现有系列/型号阶段实例 ============
INSERT INTO ck_stage (oid, code, name, icon, color, sort_order, default_folders, managed_object_types, owner_oid, owner_type, show_on_dashboard, tenant_oid, creator, updater)
SELECT gen_random_uuid(), v.code, v.name, v.icon, v.color, v.sort_order, v.folders, '["FUNCTIONAL","DOCUMENT","ENG_DOCUMENT"]',
       s.owner_oid, s.owner_type, true, s.tenant_oid, 'upgrade-jinda-simplify-stages', 'upgrade-jinda-simplify-stages'
FROM (SELECT DISTINCT owner_oid, owner_type, tenant_oid FROM ck_stage
      WHERE tenant_oid = 'f91b1946-f4cc-44ff-a32e-46fb184ee109'
        AND code IN ('IPD_CONCEPT','IPD_PLAN','IPD_DEVELOP','IPD_VERIFY','IPD_RELEASE','IPD_LIFECYCLE')) s
CROSS JOIN (VALUES
  ('JD_KICKOFF',      '立项',           'FlagOutlined',       '#1677ff', 1::int, '["立项资料","需求规格"]'),
  ('JD_DESIGN_BOM',   '设计与BOM',      'ProjectOutlined',    '#13c2c2', 2::int, '["图纸","规格书","BOM"]'),
  ('JD_SAMPLE_VERIFY','打样与验证测试', 'ExperimentOutlined', '#52c41a', 3::int, '["打样资料","测试报告"]'),
  ('JD_MP_ARCHIVE',   '量产导入与归档', 'InboxOutlined',      '#eb2f96', 4::int, '["量产资料","归档资料"]')
) AS v(code, name, icon, color, sort_order, folders)
WHERE NOT EXISTS (
  SELECT 1 FROM ck_stage x WHERE x.owner_oid = s.owner_oid AND x.code = v.code
);

-- 引用重映射（old stage oid → new stage oid，同 owner）
WITH m AS (
  SELECT o.oid AS old_oid, n.oid AS new_oid
  FROM ck_stage o
  JOIN ck_stage n ON n.owner_oid = o.owner_oid
  JOIN (VALUES ('IPD_CONCEPT','JD_KICKOFF'),('IPD_PLAN','JD_KICKOFF'),
               ('IPD_DEVELOP','JD_DESIGN_BOM'),('IPD_VERIFY','JD_SAMPLE_VERIFY'),
               ('IPD_RELEASE','JD_MP_ARCHIVE'),('IPD_LIFECYCLE','JD_MP_ARCHIVE')) AS mp(old_code, new_code)
    ON o.code = mp.old_code AND n.code = mp.new_code
  WHERE o.tenant_oid = 'f91b1946-f4cc-44ff-a32e-46fb184ee109'
)
UPDATE ck_part p SET stage_oid = m.new_oid FROM m WHERE p.stage_oid = m.old_oid;

WITH m AS (
  SELECT o.oid AS old_oid, n.oid AS new_oid
  FROM ck_stage o
  JOIN ck_stage n ON n.owner_oid = o.owner_oid
  JOIN (VALUES ('IPD_CONCEPT','JD_KICKOFF'),('IPD_PLAN','JD_KICKOFF'),
               ('IPD_DEVELOP','JD_DESIGN_BOM'),('IPD_VERIFY','JD_SAMPLE_VERIFY'),
               ('IPD_RELEASE','JD_MP_ARCHIVE'),('IPD_LIFECYCLE','JD_MP_ARCHIVE')) AS mp(old_code, new_code)
    ON o.code = mp.old_code AND n.code = mp.new_code
  WHERE o.tenant_oid = 'f91b1946-f4cc-44ff-a32e-46fb184ee109'
)
UPDATE ck_document d SET stage_oid = m.new_oid FROM m WHERE d.stage_oid = m.old_oid;

WITH m AS (
  SELECT o.oid AS old_oid, n.oid AS new_oid
  FROM ck_stage o
  JOIN ck_stage n ON n.owner_oid = o.owner_oid
  JOIN (VALUES ('IPD_CONCEPT','JD_KICKOFF'),('IPD_PLAN','JD_KICKOFF'),
               ('IPD_DEVELOP','JD_DESIGN_BOM'),('IPD_VERIFY','JD_SAMPLE_VERIFY'),
               ('IPD_RELEASE','JD_MP_ARCHIVE'),('IPD_LIFECYCLE','JD_MP_ARCHIVE')) AS mp(old_code, new_code)
    ON o.code = mp.old_code AND n.code = mp.new_code
  WHERE o.tenant_oid = 'f91b1946-f4cc-44ff-a32e-46fb184ee109'
)
UPDATE ck_eng_document e SET stage_oid = m.new_oid FROM m WHERE e.stage_oid = m.old_oid;

WITH m AS (
  SELECT o.oid AS old_oid, n.oid AS new_oid
  FROM ck_stage o
  JOIN ck_stage n ON n.owner_oid = o.owner_oid
  JOIN (VALUES ('IPD_CONCEPT','JD_KICKOFF'),('IPD_PLAN','JD_KICKOFF'),
               ('IPD_DEVELOP','JD_DESIGN_BOM'),('IPD_VERIFY','JD_SAMPLE_VERIFY'),
               ('IPD_RELEASE','JD_MP_ARCHIVE'),('IPD_LIFECYCLE','JD_MP_ARCHIVE')) AS mp(old_code, new_code)
    ON o.code = mp.old_code AND n.code = mp.new_code
  WHERE o.tenant_oid = 'f91b1946-f4cc-44ff-a32e-46fb184ee109'
)
UPDATE ck_functional f SET stage_oid = m.new_oid FROM m WHERE f.stage_oid = m.old_oid;

WITH m AS (
  SELECT o.oid AS old_oid, n.oid AS new_oid
  FROM ck_stage o
  JOIN ck_stage n ON n.owner_oid = o.owner_oid
  JOIN (VALUES ('IPD_CONCEPT','JD_KICKOFF'),('IPD_PLAN','JD_KICKOFF'),
               ('IPD_DEVELOP','JD_DESIGN_BOM'),('IPD_VERIFY','JD_SAMPLE_VERIFY'),
               ('IPD_RELEASE','JD_MP_ARCHIVE'),('IPD_LIFECYCLE','JD_MP_ARCHIVE')) AS mp(old_code, new_code)
    ON o.code = mp.old_code AND n.code = mp.new_code
  WHERE o.tenant_oid = 'f91b1946-f4cc-44ff-a32e-46fb184ee109'
)
UPDATE ck_folder f SET stage_oid = m.new_oid FROM m WHERE f.stage_oid = m.old_oid;

-- ============ 3) 方法论实例 stage_key（交付件/门/评审/规则） ============
UPDATE ck_deliverable SET stage_key = CASE stage_key
  WHEN 'IPD_CONCEPT' THEN 'JD_KICKOFF' WHEN 'IPD_PLAN' THEN 'JD_KICKOFF'
  WHEN 'IPD_DEVELOP' THEN 'JD_DESIGN_BOM' WHEN 'IPD_VERIFY' THEN 'JD_SAMPLE_VERIFY'
  WHEN 'IPD_RELEASE' THEN 'JD_MP_ARCHIVE' WHEN 'IPD_LIFECYCLE' THEN 'JD_MP_ARCHIVE' END
WHERE stage_key IN ('IPD_CONCEPT','IPD_PLAN','IPD_DEVELOP','IPD_VERIFY','IPD_RELEASE','IPD_LIFECYCLE');

UPDATE ck_gate SET stage_key = CASE stage_key
  WHEN 'IPD_CONCEPT' THEN 'JD_KICKOFF' WHEN 'IPD_PLAN' THEN 'JD_KICKOFF'
  WHEN 'IPD_DEVELOP' THEN 'JD_DESIGN_BOM' WHEN 'IPD_VERIFY' THEN 'JD_SAMPLE_VERIFY'
  WHEN 'IPD_RELEASE' THEN 'JD_MP_ARCHIVE' WHEN 'IPD_LIFECYCLE' THEN 'JD_MP_ARCHIVE' END
WHERE stage_key IN ('IPD_CONCEPT','IPD_PLAN','IPD_DEVELOP','IPD_VERIFY','IPD_RELEASE','IPD_LIFECYCLE');

UPDATE ck_review SET stage_key = CASE stage_key
  WHEN 'IPD_CONCEPT' THEN 'JD_KICKOFF' WHEN 'IPD_PLAN' THEN 'JD_KICKOFF'
  WHEN 'IPD_DEVELOP' THEN 'JD_DESIGN_BOM' WHEN 'IPD_VERIFY' THEN 'JD_SAMPLE_VERIFY'
  WHEN 'IPD_RELEASE' THEN 'JD_MP_ARCHIVE' WHEN 'IPD_LIFECYCLE' THEN 'JD_MP_ARCHIVE' END
WHERE stage_key IN ('IPD_CONCEPT','IPD_PLAN','IPD_DEVELOP','IPD_VERIFY','IPD_RELEASE','IPD_LIFECYCLE');

UPDATE ck_rule SET stage_key = CASE stage_key
  WHEN 'IPD_CONCEPT' THEN 'JD_KICKOFF' WHEN 'IPD_PLAN' THEN 'JD_KICKOFF'
  WHEN 'IPD_DEVELOP' THEN 'JD_DESIGN_BOM' WHEN 'IPD_VERIFY' THEN 'JD_SAMPLE_VERIFY'
  WHEN 'IPD_RELEASE' THEN 'JD_MP_ARCHIVE' WHEN 'IPD_LIFECYCLE' THEN 'JD_MP_ARCHIVE' END
WHERE stage_key IN ('IPD_CONCEPT','IPD_PLAN','IPD_DEVELOP','IPD_VERIFY','IPD_RELEASE','IPD_LIFECYCLE');

-- ============ 4) 删旧阶段 ============
DELETE FROM ck_stage
WHERE tenant_oid = 'f91b1946-f4cc-44ff-a32e-46fb184ee109'
  AND code IN ('IPD_CONCEPT','IPD_PLAN','IPD_DEVELOP','IPD_VERIFY','IPD_RELEASE','IPD_LIFECYCLE');

-- ============ 3b) 方法论模板 stage_key（2026-11-30 审查补遗：能力开关重开时模板需匹配新 4 阶段） ============
UPDATE ck_deliverable_template SET stage_key = CASE stage_key
  WHEN 'IPD_CONCEPT' THEN 'JD_KICKOFF' WHEN 'IPD_PLAN' THEN 'JD_KICKOFF'
  WHEN 'IPD_DEVELOP' THEN 'JD_DESIGN_BOM' WHEN 'IPD_VERIFY' THEN 'JD_SAMPLE_VERIFY'
  WHEN 'IPD_RELEASE' THEN 'JD_MP_ARCHIVE' WHEN 'IPD_LIFECYCLE' THEN 'JD_MP_ARCHIVE' END
WHERE tenant_oid = 'f91b1946-f4cc-44ff-a32e-46fb184ee109'
  AND stage_key IN ('IPD_CONCEPT','IPD_PLAN','IPD_DEVELOP','IPD_VERIFY','IPD_RELEASE','IPD_LIFECYCLE');

UPDATE ck_gate_template SET stage_key = CASE stage_key
  WHEN 'IPD_CONCEPT' THEN 'JD_KICKOFF' WHEN 'IPD_PLAN' THEN 'JD_KICKOFF'
  WHEN 'IPD_DEVELOP' THEN 'JD_DESIGN_BOM' WHEN 'IPD_VERIFY' THEN 'JD_SAMPLE_VERIFY'
  WHEN 'IPD_RELEASE' THEN 'JD_MP_ARCHIVE' WHEN 'IPD_LIFECYCLE' THEN 'JD_MP_ARCHIVE' END
WHERE tenant_oid = 'f91b1946-f4cc-44ff-a32e-46fb184ee109'
  AND stage_key IN ('IPD_CONCEPT','IPD_PLAN','IPD_DEVELOP','IPD_VERIFY','IPD_RELEASE','IPD_LIFECYCLE');

UPDATE ck_review_template SET stage_key = CASE stage_key
  WHEN 'IPD_CONCEPT' THEN 'JD_KICKOFF' WHEN 'IPD_PLAN' THEN 'JD_KICKOFF'
  WHEN 'IPD_DEVELOP' THEN 'JD_DESIGN_BOM' WHEN 'IPD_VERIFY' THEN 'JD_SAMPLE_VERIFY'
  WHEN 'IPD_RELEASE' THEN 'JD_MP_ARCHIVE' WHEN 'IPD_LIFECYCLE' THEN 'JD_MP_ARCHIVE' END
WHERE tenant_oid = 'f91b1946-f4cc-44ff-a32e-46fb184ee109'
  AND stage_key IN ('IPD_CONCEPT','IPD_PLAN','IPD_DEVELOP','IPD_VERIFY','IPD_RELEASE','IPD_LIFECYCLE');

UPDATE ck_rule_template SET stage_key = CASE stage_key
  WHEN 'IPD_CONCEPT' THEN 'JD_KICKOFF' WHEN 'IPD_PLAN' THEN 'JD_KICKOFF'
  WHEN 'IPD_DEVELOP' THEN 'JD_DESIGN_BOM' WHEN 'IPD_VERIFY' THEN 'JD_SAMPLE_VERIFY'
  WHEN 'IPD_RELEASE' THEN 'JD_MP_ARCHIVE' WHEN 'IPD_LIFECYCLE' THEN 'JD_MP_ARCHIVE' END
WHERE tenant_oid = 'f91b1946-f4cc-44ff-a32e-46fb184ee109'
  AND stage_key IN ('IPD_CONCEPT','IPD_PLAN','IPD_DEVELOP','IPD_VERIFY','IPD_RELEASE','IPD_LIFECYCLE');
