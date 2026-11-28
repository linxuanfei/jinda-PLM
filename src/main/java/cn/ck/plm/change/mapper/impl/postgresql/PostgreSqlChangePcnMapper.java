/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.change.mapper.impl.postgresql;

import cn.ck.plm.change.entity.ChangePcn;
import cn.ck.plm.change.mapper.ChangePcnMapper;
import org.apache.ibatis.annotations.Delete;
import org.apache.ibatis.annotations.Insert;
import org.apache.ibatis.annotations.Mapper;
import org.apache.ibatis.annotations.Param;
import org.apache.ibatis.annotations.Select;
import org.springframework.boot.autoconfigure.condition.ConditionalOnProperty;

import java.util.List;

/**
 * {@link ChangePcnMapper} 的 PostgreSQL 实现。
 */
@Mapper
@ConditionalOnProperty(name = "plm.database.type", havingValue = "postgresql", matchIfMissing = true)
public interface PostgreSqlChangePcnMapper extends ChangePcnMapper {

    String COLUMNS = "oid, code, name, summary, notice_oid, request_oid, product_name, change_type, "
            + "effective_date, items_json, status, published_at, published_by, "
            + "tenant_oid, creator, created_at, updater, updated_at";

    @Override
    @Insert("INSERT INTO ck_change_pcn (" + COLUMNS + ") VALUES ("
            + "#{oid}, #{code}, #{name}, #{summary}, #{noticeOid}, #{requestOid}, #{productName}, #{changeType}, "
            + "#{effectiveDate}, #{itemsJson}, #{status}, #{publishedAt}, #{publishedBy}, "
            + "#{tenantOid}, #{creator}, #{createdAt}, #{updater}, #{updatedAt})")
    int insert(ChangePcn pcn);

    @Override
    @Delete("DELETE FROM ck_change_pcn WHERE oid = #{oid}")
    int deleteByOid(@Param("oid") String oid);

    @Override
    @Select("SELECT " + COLUMNS + " FROM ck_change_pcn WHERE oid = #{oid}")
    ChangePcn selectByOid(@Param("oid") String oid);

    @Override
    @Select("SELECT " + COLUMNS + " FROM ck_change_pcn WHERE notice_oid = #{noticeOid}")
    ChangePcn selectByNoticeOid(@Param("noticeOid") String noticeOid);

    @Override
    @Select("<script>"
            + "SELECT " + COLUMNS + " FROM ck_change_pcn"
            + " WHERE tenant_oid = #{tenantOid}"
            + "<if test='keyword != null and keyword != \"\"'>"
            + " AND (code ILIKE '%' || #{keyword} || '%' OR name ILIKE '%' || #{keyword} || '%'"
            + " OR product_name ILIKE '%' || #{keyword} || '%')"
            + "</if>"
            + " ORDER BY created_at DESC"
            + "</script>")
    List<ChangePcn> selectList(@Param("tenantOid") String tenantOid, @Param("keyword") String keyword);

    @Override
    @Select("SELECT COUNT(*) FROM ck_change_pcn WHERE tenant_oid = #{tenantOid} AND code LIKE #{codePrefix} || '%'")
    int countByCodePrefix(@Param("codePrefix") String codePrefix, @Param("tenantOid") String tenantOid);
}
