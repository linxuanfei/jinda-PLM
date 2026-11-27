-- 演示环境：给 demo 账号追加「平台管理员」角色（本租户副本）
--
-- 目的：同一个账号既能用「演示企业」的业务数据，又能在左侧看到「系统配置」
--      全部菜单（文件存储、模型配置、页面设计器、安全策略、租户审核、行业包、问题反馈）。
-- 说明：角色按租户隔离，平台管理员原本只属于平台租户；这里给演示企业租户
--      建一份 PLATFORM_ADMIN 副本并绑定给 demo，属于本地演示专用做法。
--
-- 用法：
--   docker exec -i plm-app-db psql -U plm -d ck_plm < scripts/demo-admin-role.sql
-- 幂等：重复执行不会重复创建角色或绑定。

BEGIN;

INSERT INTO ck_role (oid, code, name, description, role_type, tenant_oid, creator, created_at, updater, updated_at)
SELECT gen_random_uuid()::text, 'PLATFORM_ADMIN', '平台管理员',
       '演示环境：租户内平台管理员副本（可看全部后台菜单）', 'PLATFORM',
       u.tenant_oid, 'system', now(), 'system', now()
FROM ck_user u
WHERE u.username = 'demo'
  AND NOT EXISTS (
      SELECT 1 FROM ck_role r WHERE r.code = 'PLATFORM_ADMIN' AND r.tenant_oid = u.tenant_oid
  );

INSERT INTO ck_role_member (oid, user_oid, role_oid, tenant_oid, creator, created_at, updater, updated_at)
SELECT gen_random_uuid()::text, u.oid, r.oid, u.tenant_oid, 'system', now(), 'system', now()
FROM ck_user u
JOIN ck_role r ON r.code = 'PLATFORM_ADMIN' AND r.tenant_oid = u.tenant_oid
WHERE u.username = 'demo'
  AND NOT EXISTS (
      SELECT 1 FROM ck_role_member rm WHERE rm.role_oid = r.oid AND rm.user_oid = u.oid
  );

COMMIT;
