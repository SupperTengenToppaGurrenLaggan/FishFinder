package com.example.fishfinderapp;

public class FishingInfoRequest {
    private String region;
    private String fish;
    private String status_filter;
    private boolean include_expired;
    private String target_date;

    public FishingInfoRequest(String region, String fish) {
        this(region, fish, "active", "");
    }

    public FishingInfoRequest(String region, String fish, String statusFilter) {
        this(region, fish, statusFilter, "");
    }

    public FishingInfoRequest(String region, String fish, String statusFilter, String targetDate) {
        this.region = region;
        this.fish = fish;
        this.status_filter = statusFilter == null || statusFilter.trim().isEmpty()
                ? "active"
                : statusFilter;
        this.include_expired = "expired".equals(this.status_filter) || "all".equals(this.status_filter);
        this.target_date = targetDate == null ? "" : targetDate;
    }

    public String getRegion() { return region; }
    public String getFish() { return fish; }
    public String getStatus_filter() { return status_filter; }
    public boolean isInclude_expired() { return include_expired; }
    public String getTarget_date() { return target_date; }
}
