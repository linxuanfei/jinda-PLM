/*
 * Copyright (c) 2026 津达电子
 * All rights reserved.
 *
 * @author 津达电子信息化部
 */

package cn.ck.plm.base.service.spi;

import cn.ck.plm.base.entity.NumberSegment;
import com.fasterxml.jackson.databind.ObjectMapper;
import org.slf4j.Logger;
import org.slf4j.LoggerFactory;
import org.springframework.stereotype.Component;

import java.util.Collections;
import java.util.LinkedHashMap;
import java.util.Map;

/**
 * FORM_FIELD 类型段值提供器 —— 从新建实体的表单字段取值，拼进编码。
 *
 * <p>背景：料号规则里有些段（型态、型态码、P 数、颜色、电镀…）由「这个产品是什么」决定，
 * 编号引擎推不出来，只能取新建表单里工程师填的值。本 Provider 支持这类段。
 *
 * <p>段配置（{@code config} JSON）：
 * <pre>{@code
 * {
 *   "field":   "pins",                 // 必填：表单字段名（payload 键）
 *   "prefix":  "",                     // 可选：值前缀
 *   "suffix":  "P",                    // 可选：值后缀（P 数段 → "3P"）
 *   "default": "",                     // 可选：字段为空时的兜底值
 *   "map":     {"1.25mm": "1.25T"}     // 可选：值映射（表单值 → 编码段值）
 * }
 * }</pre>
 *
 * <p>生成逻辑：取 context[field] → 空则用 default → 命中 map 则替换 → 校验格式 → 拼 prefix/suffix。
 * 2026-11-28 起：生成时缺段值（无 default 兜底）不再输出空串，而是抛
 * {@link IllegalArgumentException} 由调用方拦截 —— 空值拼号会产出 "T---P-" 半截号主数据。
 * 段值同时做格式校验：只允许字母/数字/点/连字符、单段 ≤ 40 字符、P 数必须为整数。
 */
@Component
public class FormFieldValueProvider implements SegmentValueProvider {

    private static final Logger log = LoggerFactory.getLogger(FormFieldValueProvider.class);
    private static final ObjectMapper MAPPER = new ObjectMapper();

    @Override
    public boolean supports(String segmentType) {
        return "FORM_FIELD".equalsIgnoreCase(segmentType);
    }

    @Override
    public String generate(NumberSegment segment, boolean increment) {
        return generate(segment, increment, Collections.emptyMap());
    }

    @Override
    public String generate(NumberSegment segment, boolean increment, Map<String, Object> context) {
        String config = segment.getConfig();
        if (config == null || config.isBlank()) {
            log.warn("FORM_FIELD 段未配置 field (segmentOid={})", segment.getOid());
            return "";
        }

        String field;
        String label;
        String prefix = "";
        String suffix = "";
        String defaultValue = "";
        boolean optional = false;
        Map<String, Object> valueMap = Collections.emptyMap();
        try {
            @SuppressWarnings("unchecked")
            Map<String, Object> configMap = MAPPER.readValue(config, Map.class);
            field = asString(configMap.get("field"));
            label = asString(configMap.get("label"));
            prefix = asString(configMap.get("prefix"));
            suffix = asString(configMap.get("suffix"));
            defaultValue = asString(configMap.get("default"));
            optional = Boolean.TRUE.equals(configMap.get("optional"));
            Object rawMap = configMap.get("map");
            if (rawMap instanceof Map) {
                @SuppressWarnings("unchecked")
                Map<String, Object> m = (Map<String, Object>) rawMap;
                valueMap = m;
            }
        } catch (Exception e) {
            log.warn("FORM_FIELD 段 config 解析失败 (segmentOid={}): {}", segment.getOid(), e.getMessage());
            return "";
        }

        if (field == null || field.isBlank()) {
            log.warn("FORM_FIELD 段 config 中未找到 field (segmentOid={})", segment.getOid());
            return "";
        }

        String value = context == null ? null : asString(context.get(field));
        if (value == null || value.isBlank()) {
            value = defaultValue;
        }
        // 可选段（2026-11-28，B05 第 7 段「特殊码」）：值为空时整段不产出内容
        // （不报错、不加前后缀）—— 特殊码是可选尾巴，不是必填段。
        if ((value == null || value.isBlank()) && optional) {
            return "";
        }
        if (value != null && !value.isBlank() && valueMap != null && valueMap.containsKey(value)) {
            value = asString(valueMap.get(value));
        }

        // 2026-11-28 修复（BUG-1 必填校验 / BUG-3 段值格式校验）：
        // 1) 必填：生成路径（doIncrement=true）缺段值必须报错 —— 空值拼号会产出 "T---P-"
        //    这类半截号直接进主数据；预览路径同样报错，比展示半截号更诚实。
        // 2) 格式：段值只允许字母 / 数字 / 点 / 连字符，长度 ≤ 40，P 数必须是整数。
        String displayName = (label != null && !label.isBlank()) ? label : field;
        if (value == null || value.isBlank()) {
            throw new IllegalArgumentException("编码段「" + displayName + "」未填写，无法生成料号（字段: " + field + "）");
        }
        if (value.length() > 40) {
            throw new IllegalArgumentException("编码段「" + displayName + "」超长（最多 40 字符，当前 " + value.length() + "）");
        }
        if (!value.matches("[A-Za-z0-9.\\-]+")) {
            throw new IllegalArgumentException("编码段「" + displayName + "」取值 '" + value
                    + "' 含非法字符（只允许字母、数字、点、连字符）");
        }
        if ("pins".equalsIgnoreCase(field) && !value.matches("\\d+")) {
            throw new IllegalArgumentException("编码段「" + displayName + "」必须是整数（P 数），当前值: " + value);
        }
        return (prefix == null ? "" : prefix) + value + (suffix == null ? "" : suffix);
    }

    private static String asString(Object value) {
        if (value == null) {
            return null;
        }
        String s = String.valueOf(value).trim();
        return s;
    }
}
