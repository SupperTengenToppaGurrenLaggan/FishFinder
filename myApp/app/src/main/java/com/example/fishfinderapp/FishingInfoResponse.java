package com.example.fishfinderapp;

public class FishingInfoResponse {
    private boolean found;
    private String message;
    private String title;
    private String summary;
    private String place;
    private String bait;
    private String bite;
    private String recommendation;
    private String date;
    private String published_date;
    private String catch_date;
    private String freshness_status;
    private boolean is_archive;
    private String relevance_note;
    private String region;
    private String fish;
    private String text;
    private String link;
    private String source_channel;
    private String location_raw;
    private String location_normalized;
    private String location_type;
    private String location_confidence;
    private Double latitude;
    private Double longitude;
    private Long map_location_id;
    private String full_text;

    public boolean isFound() { return found; }
    public String getMessage() { return message; }
    public String getTitle() { return title; }
    public String getSummary() { return summary; }
    public String getPlace() { return place; }
    public String getBait() { return bait; }
    public String getBite() { return bite; }
    public String getRecommendation() { return recommendation; }
    public String getDate() { return date; }
    public String getPublished_date() { return published_date; }
    public String getCatch_date() { return catch_date; }
    public String getFreshness_status() { return freshness_status; }
    public boolean isArchive() { return is_archive; }
    public String getRelevance_note() { return relevance_note; }
    public String getRegion() { return region; }
    public String getFish() { return fish; }
    public String getText() { return text; }
    public String getLink() { return link; }
    public String getSource_channel() { return source_channel; }
    public String getLocation_raw() { return location_raw; }
    public String getLocation_normalized() { return location_normalized; }
    public String getLocation_type() { return location_type; }
    public String getLocation_confidence() { return location_confidence; }
    public Double getLatitude() { return latitude; }
    public Double getLongitude() { return longitude; }
    public Long getMap_location_id() { return map_location_id; }
    public String getFull_text() { return full_text; }

    public void setFound(boolean found) { this.found = found; }
    public void setMessage(String message) { this.message = message; }
    public void setTitle(String title) { this.title = title; }
    public void setSummary(String summary) { this.summary = summary; }
    public void setPlace(String place) { this.place = place; }
    public void setBait(String bait) { this.bait = bait; }
    public void setBite(String bite) { this.bite = bite; }
    public void setRecommendation(String recommendation) { this.recommendation = recommendation; }
    public void setDate(String date) { this.date = date; }
    public void setPublished_date(String published_date) { this.published_date = published_date; }
    public void setCatch_date(String catch_date) { this.catch_date = catch_date; }
    public void setFreshness_status(String freshness_status) { this.freshness_status = freshness_status; }
    public void setIs_archive(boolean is_archive) { this.is_archive = is_archive; }
    public void setRelevance_note(String relevance_note) { this.relevance_note = relevance_note; }
    public void setRegion(String region) { this.region = region; }
    public void setFish(String fish) { this.fish = fish; }
    public void setText(String text) { this.text = text; }
    public void setLink(String link) { this.link = link; }
    public void setSource_channel(String source_channel) { this.source_channel = source_channel; }
    public void setLocation_raw(String location_raw) { this.location_raw = location_raw; }
    public void setLocation_normalized(String location_normalized) { this.location_normalized = location_normalized; }
    public void setLocation_type(String location_type) { this.location_type = location_type; }
    public void setLocation_confidence(String location_confidence) { this.location_confidence = location_confidence; }
    public void setLatitude(Double latitude) { this.latitude = latitude; }
    public void setLongitude(Double longitude) { this.longitude = longitude; }
    public void setMap_location_id(Long map_location_id) { this.map_location_id = map_location_id; }
    public void setFull_text(String full_text) { this.full_text = full_text; }
}
