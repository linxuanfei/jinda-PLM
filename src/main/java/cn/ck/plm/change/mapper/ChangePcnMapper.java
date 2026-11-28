/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.change.mapper;

import cn.ck.plm.change.entity.ChangePcn;

import java.util.List;

/**
 * PCN 数据访问契约（数据库无关）。
 */
public interface ChangePcnMapper {

    int insert(ChangePcn pcn);

    int deleteByOid(String oid);

    ChangePcn selectByOid(String oid);

    /** 一张 ECN 最多一份 PCN：按来源通告查（发布防重） */
    ChangePcn selectByNoticeOid(String noticeOid);

    /** 租户内 PCN 列表（按创建时间倒序；keyword 匹配编号/标题/产品） */
    List<ChangePcn> selectList(String tenantOid, String keyword);

    /** 编号前缀计数（PCN-yyyyMM- 按月流水） */
    int countByCodePrefix(String codePrefix, String tenantOid);
}
