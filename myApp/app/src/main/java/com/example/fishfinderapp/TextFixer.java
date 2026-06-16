package com.example.fishfinderapp;

import java.nio.charset.Charset;
import java.nio.charset.StandardCharsets;

/**
 * Small UI-side safety net for texts received from API/cache.
 * It fixes common UTF-8 -> Windows-1251 mojibake and a few known parser leftovers.
 */
public final class TextFixer {
    private static final Charset WINDOWS_1251 = Charset.forName("windows-1251");
    private static final Charset CP866 = Charset.forName("CP866");

    private TextFixer() {}

    public static String fix(String value) {
        if (value == null) {
            return null;
        }

        String result = value.trim();
        if (result.isEmpty()) {
            return result;
        }

        if (looksLikeMojibake(result)) {
            String decoded = decodeWindows1251Mojibake(result);
            if (isBetter(decoded, result)) {
                result = decoded;
            }
        }

        if (looksLikeConsoleMojibake(result)) {
            String decoded = decodeCp866ConsoleMojibake(result);
            if (isBetter(decoded, result)) {
                result = decoded;
            }
        }

        result = fixKnownRussianPrefixes(result);
        return result;
    }

    private static boolean looksLikeMojibake(String value) {
        return value.contains("Ð")
                || value.contains("Ñ")
                || value.contains("вЂ")
                || value.contains("â")
                || value.contains("Р ")
                || value.contains("С‚");
    }

    private static String decodeWindows1251Mojibake(String value) {
        try {
            return new String(value.getBytes(WINDOWS_1251), StandardCharsets.UTF_8).trim();
        } catch (Exception ignored) {
            return value;
        }
    }

    private static boolean looksLikeConsoleMojibake(String value) {
        return value.contains("╥")
                || value.contains("╤")
                || value.contains("╩")
                || value.contains("├")
                || value.contains("┬")
                || value.contains("№")
                || value.contains("Є");
    }

    private static String decodeCp866ConsoleMojibake(String value) {
        try {
            return new String(value.getBytes(CP866), WINDOWS_1251).trim();
        } catch (Exception ignored) {
            return value;
        }
    }

    private static boolean isBetter(String decoded, String original) {
        if (decoded == null || decoded.isEmpty() || decoded.equals(original)) {
            return false;
        }
        return score(decoded) > score(original);
    }

    private static int score(String value) {
        int score = 0;
        for (int i = 0; i < value.length(); i++) {
            char c = value.charAt(i);
            if ((c >= 'А' && c <= 'я') || c == 'ё' || c == 'Ё') {
                score += 3;
            }
            if (c == 'Ð' || c == 'Ñ' || c == 'â') {
                score -= 2;
            }
            if (c == '�') {
                score -= 5;
            }
        }
        return score;
    }

    private static String fixKnownRussianPrefixes(String value) {
        String result = value;
        result = fixMissingPrefix(result, "ыба:", "Рыба:");
        result = fixMissingPrefix(result, "ыба ", "Рыба ");
        result = fixMissingPrefix(result, "ата:", "Дата:");
        result = fixMissingPrefix(result, "егион:", "Регион:");
        result = fixMissingPrefix(result, "есто:", "Место:");
        result = fixMissingPrefix(result, "риманка:", "Приманка:");
        result = fixMissingPrefix(result, "екомендация:", "Рекомендация:");
        result = fixMissingPrefix(result, "сылка", "Ссылка");
        return result;
    }

    private static String fixMissingPrefix(String value, String brokenPrefix, String fixedPrefix) {
        if (value.startsWith(brokenPrefix)) {
            return fixedPrefix + value.substring(brokenPrefix.length());
        }
        return value;
    }
}
