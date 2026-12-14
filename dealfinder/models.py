from django.conf import settings
from django.db import models


class Search(models.Model):
    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="deal_searches")
    name = models.CharField(max_length=80)
    models_wanted = models.CharField(max_length=300, blank=True)
    year_min = models.PositiveIntegerField(null=True, blank=True)
    year_max = models.PositiveIntegerField(null=True, blank=True)
    budget_min = models.PositiveBigIntegerField(null=True, blank=True)
    budget_max = models.PositiveBigIntegerField(null=True, blank=True)
    locations = models.CharField(max_length=300, blank=True)
    transmission = models.CharField(max_length=12, blank=True)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["created_at"]

    def __str__(self):
        return self.name


class Deal(models.Model):
    """A car read from an advert the user supplied. Blank means the advert did not say."""

    user = models.ForeignKey(settings.AUTH_USER_MODEL, on_delete=models.CASCADE, related_name="deals")
    text = models.TextField()
    group = models.CharField(max_length=120)
    sender = models.CharField(max_length=120, null=True, blank=True)
    posted_at = models.DateTimeField(null=True, blank=True)
    content_hash = models.CharField(max_length=64)

    make = models.CharField(max_length=40, null=True, blank=True)
    model = models.CharField(max_length=60, null=True, blank=True)
    year = models.PositiveIntegerField(null=True, blank=True)
    asking_price = models.PositiveBigIntegerField(null=True, blank=True)
    price_assumed = models.BooleanField(default=False)
    condition = models.CharField(max_length=30, null=True, blank=True)
    mileage_text = models.CharField(max_length=60, null=True, blank=True)
    transmission = models.CharField(max_length=20, null=True, blank=True)
    location = models.CharField(max_length=80, null=True, blank=True)
    seller_contact = models.CharField(max_length=40, null=True, blank=True)
    claims = models.JSONField(default=list)
    warnings = models.JSONField(default=list)

    search = models.ForeignKey(Search, null=True, blank=True, on_delete=models.SET_NULL)
    score = models.PositiveSmallIntegerField(null=True, blank=True)
    coverage = models.FloatField(null=True, blank=True)
    repost_count = models.PositiveIntegerField(default=0)
    duplicate_of = models.ForeignKey("self", null=True, blank=True, on_delete=models.SET_NULL)
    saved = models.BooleanField(default=False)
    created_at = models.DateTimeField(auto_now_add=True)

    class Meta:
        ordering = ["-created_at", "-id"]
        constraints = [models.UniqueConstraint(fields=["user", "content_hash"], name="one_advert_per_user")]

    @property
    def title(self):
        parts = [str(p) for p in (self.year, self.make, self.model) if p]
        return " ".join(parts) or "Vehicle (details unclear)"

    @property
    def condition_display(self):
        return self.condition.replace("_", " ") if self.condition else ""

    @property
    def price_display(self):
        return None if self.asking_price is None else f"\u20a6{self.asking_price:,}"

    @property
    def coverage_percent(self):
        return None if self.coverage is None else round(self.coverage * 100)

    @property
    def is_match(self):
        return self.score is not None and self.score >= 60 and (self.coverage or 0) >= 0.5
