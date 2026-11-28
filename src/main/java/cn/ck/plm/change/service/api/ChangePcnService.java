/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.change.service.api;

import cn.ck.plm.change.entity.ChangePcn;

import java.time.LocalDate;
import java.util.List;

/**
 * PCN（产品变更通知）服务契约。
 */
public interface ChangePcnService {

    /**
     * 从 ECN 发布 PCN：状态门控（审批通过后）+ 一张 ECN 一份 PCN + 受影响对象新旧对照快照。
     *
     * @return 生成的 PCN
     */
    ChangePcn publishForNotice(String noticeOid, LocalDate effectiveDate, String summary);

    List<ChangePcn> list(String keyword);

    ChangePcn getByOid(String oid);

    /** 按来源 ECN 查（未发布返回 null） */
    ChangePcn getByNoticeOid(String noticeOid);

    void deleteByOid(String oid);
}
