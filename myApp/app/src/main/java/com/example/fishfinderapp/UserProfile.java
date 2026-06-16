package com.example.fishfinderapp;

public class UserProfile {
    private final String userId;
    private final String name;
    private final String phone;
    private final String city;
    private final String favoriteFish;
    private final String avatarUri;

    public UserProfile(String userId, String name, String phone, String city, String favoriteFish, String avatarUri) {
        this.userId = userId;
        this.name = name;
        this.phone = phone;
        this.city = city;
        this.favoriteFish = favoriteFish;
        this.avatarUri = avatarUri;
    }

    public String getUserId() {
        return userId;
    }

    public String getName() {
        return name;
    }

    public String getPhone() {
        return phone;
    }

    public String getCity() {
        return city;
    }

    public String getFavoriteFish() {
        return favoriteFish;
    }


    public String getAvatarUri() {
        return avatarUri;
    }
}
