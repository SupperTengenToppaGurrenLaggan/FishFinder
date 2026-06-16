package com.example.fishfinderapp;

import retrofit2.Call;
import retrofit2.http.Body;
import retrofit2.http.GET;
import retrofit2.http.POST;

public interface ApiService {
    @POST("/register_user")
    Call<RegisterResponse> registerUser(@Body RegisterRequest request);

    @GET("/cities")
    Call<CitiesResponse> getCities();

    @GET("/actual_posts")
    Call<ActualPostsResponse> getActualPosts();

    @GET("/gear_recommendations")
    Call<GearRecommendationsResponse> getGearRecommendations();

    @POST("/update_profile")
    Call<UpdateProfileResponse> updateProfile(@Body UpdateProfileRequest request);

    @POST("/update_push_settings")
    Call<UpdatePushSettingsResponse> updatePushSettings(@Body UpdatePushSettingsRequest request);

    @POST("/get_fishing_info")
    Call<FishingInfoResponse> getFishingInfo(@Body FishingInfoRequest request);

    @GET("/search_options")
    Call<SearchOptionsResponse> getSearchOptions();
}