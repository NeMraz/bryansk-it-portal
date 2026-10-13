from django.contrib import admin

from .models import PortfolioItem, Profile, ProfileComment, Skill, UserSkill

admin.site.register(Profile)


@admin.register(Skill)
class SkillAdmin(admin.ModelAdmin):
    list_display = ('name', 'category')
    list_filter = ('category',)
    search_fields = ('name',)


@admin.register(UserSkill)
class UserSkillAdmin(admin.ModelAdmin):
    list_display = ('user', 'skill', 'level')
    list_filter = ('level',)


@admin.register(PortfolioItem)
class PortfolioItemAdmin(admin.ModelAdmin):
    list_display = ('title', 'user', 'kind', 'year')
    list_filter = ('kind',)
    search_fields = ('title', 'description')


@admin.register(ProfileComment)
class ProfileCommentAdmin(admin.ModelAdmin):
    list_display = ('owner', 'author', 'created_at')