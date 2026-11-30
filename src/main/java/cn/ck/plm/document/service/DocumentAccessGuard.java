/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.document.service;

import cn.ck.plm.iam.entity.Role;
import cn.ck.plm.iam.entity.User;
import cn.ck.plm.iam.service.api.UserService;
import org.springframework.jdbc.core.JdbcTemplate;
import org.springframework.stereotype.Component;

import java.util.List;
import java.util.Set;

/**
 * 文档访问控制（2026-11-30 用户口径：模具设计图纸是核心资料，仅模具相关人可看）。
 *
 * <p>最小实现：以文档类型为粒度。类型为 {@link #TYPE_MOLD_DRAWING}（模具图纸）的文档
 * 属于受限文档，只有持有以下任一角色的账号能查看/下载：
 * <ul>
 *   <li>PROCESS_ENGINEER（工艺工程师 —— 模具设计师挂此角色）</li>
 *   <li>HARDWARE_LEAD（硬件主管 —— 研发副总）</li>
 *   <li>COMPANY_LEADER（公司领导 —— 总经理）</li>
 *   <li>PLATFORM_ADMIN / TENANT_ADMIN（管理员）</li>
 * </ul>
 *
 * <p>受限判断目前是类型级（不看文件夹/系列）：模具图纸放到哪个系列，
 * 限制都跟着类型走 —— 用户只要求「把模具设计图限制了先」，暂不做通用 ACL。
 * 后续要做「文档级可见范围字段」时，把这里换成通用实现即可。
 */
@Component
public class DocumentAccessGuard {

    /** 受限文档类型：模具图纸 */
    public static final String TYPE_MOLD_DRAWING = "DOC_MOLD_DRAWING";

    /** 可查看模具图纸的角色 */
    private static final Set<String> MOLD_VIEW_ROLES = Set.of(
            "PROCESS_ENGINEER", "HARDWARE_LEAD", "COMPANY_LEADER",
            "PLATFORM_ADMIN", "TENANT_ADMIN");

    private final UserService userService;
    private final JdbcTemplate jdbcTemplate;

    public DocumentAccessGuard(UserService userService, JdbcTemplate jdbcTemplate) {
        this.userService = userService;
        this.jdbcTemplate = jdbcTemplate;
    }

    /** 该文档类型是否受限 */
    public boolean isRestrictedType(String typeDefinitionCode) {
        return TYPE_MOLD_DRAWING.equals(typeDefinitionCode);
    }

    /** 当前用户名是否允许查看受限文档（按角色） */
    public boolean mayViewRestricted(String username) {
        if (username == null || username.isBlank()) {
            return false;
        }
        User user = userService.findByUsername(username);
        if (user == null) {
            return false;
        }
        List<Role> roles = userService.getUserRoles(user.getOid());
        if (roles == null) {
            return false;
        }
        return roles.stream()
                .map(Role::getCode)
                .anyMatch(MOLD_VIEW_ROLES::contains);
    }

    /**
     * 主文件所属文档的类型码：ckfile oid → 文档迭代 → 文档主对象。
     * 查不到（独立文件、工程数据等）返回 null，视为不限制。
     */
    public String ownerDocTypeOfFile(String ckfileOid) {
        if (ckfileOid == null || ckfileOid.isBlank()) {
            return null;
        }
        List<String> rows = jdbcTemplate.queryForList(
                "select d.type_definition_code from ck_document d "
                        + "join ck_document_iteration i on i.master_oid = d.oid "
                        + "where i.ckfile_oid = ? limit 1",
                String.class, ckfileOid);
        return rows.isEmpty() ? null : rows.get(0);
    }

    /**
     * 附件所属文档的类型码：ck_attachment.owner_oid 是文档主对象时，附件随文档受限。
     * 附件挂在其它宿主（变更单等）上时查不到 → null，视为不限制。
     */
    public String ownerDocTypeOfAttachment(String attachmentOid) {
        if (attachmentOid == null || attachmentOid.isBlank()) {
            return null;
        }
        List<String> rows = jdbcTemplate.queryForList(
                "select d.type_definition_code from ck_attachment a "
                        + "join ck_document d on d.oid = a.owner_oid "
                        + "where a.oid = ? limit 1",
                String.class, attachmentOid);
        return rows.isEmpty() ? null : rows.get(0);
    }

    /** 文档主对象的类型码（列表过滤用）；查不到返回 null */
    public String docTypeOf(String docOid) {
        if (docOid == null || docOid.isBlank()) {
            return null;
        }
        List<String> rows = jdbcTemplate.queryForList(
                "select type_definition_code from ck_document where oid = ? limit 1",
                String.class, docOid);
        return rows.isEmpty() ? null : rows.get(0);
    }
}
