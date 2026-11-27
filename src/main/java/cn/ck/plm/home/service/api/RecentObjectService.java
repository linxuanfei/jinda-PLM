/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.home.service.api;

import cn.ck.plm.home.dto.RecentObjectVO;

import java.util.List;

/**
 * 「我最近创建/修改过的对象」服务契约 —— 工作台用。
 */
public interface RecentObjectService {

    /**
     * 查询当前用户最近创建或修改过的业务对象（跨类型，按时间倒序）。
     *
     * @param days  时间窗口（天，1~90）
     * @param limit 总条数上限（1~50）
     */
    List<RecentObjectVO> findMyRecentObjects(int days, int limit);
}
