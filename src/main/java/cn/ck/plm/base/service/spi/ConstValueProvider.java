/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.base.service.spi;

import cn.ck.plm.base.entity.NumberSegment;
import org.springframework.stereotype.Component;

/**
 * CONST 类型段值提供器 —— 返回固定文本。
 */
@Component
public class ConstValueProvider implements SegmentValueProvider {

    @Override
    public boolean supports(String segmentType) {
        return "CONST".equalsIgnoreCase(segmentType);
    }

    @Override
    public String generate(NumberSegment segment, boolean increment) {
        return segment.getFixedValue() != null ? segment.getFixedValue() : "";
    }
}
