package com.example.fishfinderapp;

import android.content.Context;
import android.content.SharedPreferences;

import androidx.annotation.Nullable;

public class LocalDatabaseHelper {

    private static final String PREFS_NAME = "fishfinder_local_prefs";
    private static final String PREFIX_RESULT = "result_";
    private static final String KEY_DEVICE_UUID = "device_uuid";

    private final SharedPreferences prefs;

    public LocalDatabaseHelper(@Nullable Context context) {
        if (context == null) {
            throw new IllegalArgumentException("Context is required");
        }
        this.prefs = context.getApplicationContext().getSharedPreferences(PREFS_NAME, Context.MODE_PRIVATE);
    }

    public void saveUser(String userId, String name, String phone, String city, String fish) {
        saveUser(userId, name, phone, city, fish, null);
    }

    public void saveUser(String userId, String name, String phone, String city, String fish, String avatarUri) {
        SharedPreferences.Editor editor = prefs.edit()
                .putString("user_id", safe(userId))
                .putString("name", safe(name))
                .putString("phone", safe(phone))
                .putString("city", safe(city))
                .putString("fish", safe(fish));
        if (avatarUri != null) editor.putString("avatar_uri", avatarUri);
        editor.apply();
    }

    public void updateProfile(String name, String city, String fish, String avatarUri) {
        SharedPreferences.Editor editor = prefs.edit()
                .putString("name", safe(name))
                .putString("city", safe(city))
                .putString("fish", safe(fish));
        if (avatarUri != null) editor.putString("avatar_uri", avatarUri);
        editor.apply();
    }

    public boolean hasUser() {
        String userId = prefs.getString("user_id", "");
        return userId != null && !userId.trim().isEmpty();
    }

    /**
     * Возвращает стабильный UUID устройства.
     * Создаётся один раз и сохраняется в SharedPreferences, не меняется после перезапуска.
     */
    public String getOrCreateDeviceUuid() {
        String existing = prefs.getString(KEY_DEVICE_UUID, "");
        if (existing != null && !existing.isEmpty()) return existing;
        String uuid = java.util.UUID.randomUUID().toString();
        prefs.edit().putString(KEY_DEVICE_UUID, uuid).apply();
        return uuid;
    }

    @Nullable
    public UserProfile getUser() {
        if (!hasUser()) return null;
        return new UserProfile(
                prefs.getString("user_id", ""),
                prefs.getString("name", ""),
                prefs.getString("phone", ""),
                prefs.getString("city", ""),
                prefs.getString("fish", ""),
                prefs.getString("avatar_uri", null)
        );
    }

    public void saveQuiz(String region, String fish) {
        prefs.edit()
                .putString("quiz_region", safe(region))
                .putString("quiz_fish", safe(fish))
                .apply();
    }

    @Nullable
    public QuizState getLastQuiz() {
        String region = prefs.getString("quiz_region", "");
        String fish = prefs.getString("quiz_fish", "");
        if ((region == null || region.trim().isEmpty()) && (fish == null || fish.trim().isEmpty())) {
            return null;
        }
        return new QuizState(region, fish);
    }

    public void saveFishingResult(FishingInfoResponse response) {
        if (response == null) return;
        String prefix = PREFIX_RESULT + buildCacheKey(response.getRegion(), response.getFish()) + "_";
        prefs.edit()
                .putString(prefix + "region", safe(response.getRegion()))
                .putString(prefix + "fish", safe(response.getFish()))
                .putString(prefix + "title", safe(response.getTitle()))
                .putString(prefix + "summary", safe(response.getSummary()))
                .putString(prefix + "place", safe(response.getPlace()))
                .putString(prefix + "bait", safe(response.getBait()))
                .putString(prefix + "bite", safe(response.getBite()))
                .putString(prefix + "recommendation", safe(response.getRecommendation()))
                .putString(prefix + "source_channel", safe(response.getSource_channel()))
                .putString(prefix + "date", safe(response.getDate()))
                .putString(prefix + "link", safe(response.getLink()))
                .putString(prefix + "full_text", safe(response.getFull_text()))
                .apply();
    }

    @Nullable
    public FishingInfoResponse getFishingResult(String region, String fish) {
        String prefix = PREFIX_RESULT + buildCacheKey(region, fish) + "_";
        String savedRegion = prefs.getString(prefix + "region", "");
        String savedFish = prefs.getString(prefix + "fish", "");
        if ((savedRegion == null || savedRegion.trim().isEmpty()) && (savedFish == null || savedFish.trim().isEmpty())) {
            return null;
        }

        FishingInfoResponse result = new FishingInfoResponse();
        result.setFound(true);
        result.setRegion(savedRegion);
        result.setFish(savedFish);
        result.setTitle(prefs.getString(prefix + "title", ""));
        result.setSummary(prefs.getString(prefix + "summary", ""));
        result.setPlace(prefs.getString(prefix + "place", ""));
        result.setBait(prefs.getString(prefix + "bait", ""));
        result.setBite(prefs.getString(prefix + "bite", ""));
        result.setRecommendation(prefs.getString(prefix + "recommendation", ""));
        result.setSource_channel(prefs.getString(prefix + "source_channel", ""));
        result.setDate(prefs.getString(prefix + "date", ""));
        result.setLink(prefs.getString(prefix + "link", ""));
        result.setFull_text(prefs.getString(prefix + "full_text", ""));
        return result;
    }

    private String buildCacheKey(String region, String fish) {
        String safeRegion = region == null ? "" : region.trim().toLowerCase();
        String safeFish = fish == null ? "" : fish.trim().toLowerCase();
        return safeRegion + "__" + safeFish;
    }

    private String safe(String value) {
        return value == null ? "" : value;
    }
}
