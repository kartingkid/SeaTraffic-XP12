# I have no idea what I'm doing, but it sort of works

# Plugin name
NAME=SeaTraffic
# Version number
PLUGINVERSION=3.4
# Build target
TARGET=lin.xpl
# Build directory
BUILDDIR=$(CURDIR)/build
# Source directory
SOURCEDIR=$(CURDIR)/src
# Location of the SDK directory
XPSDK=$(CURDIR)/SDK
# Path to SDK headers and widgets
INCL=-I$(XPSDK)/CHeaders/XPLM -I$(XPSDK)/CHeaders/Widgets
# List of C flags
CFLAGS=-m64 -Wno-missing-braces -static-libgcc -shared -fPIC -fvisibility=hidden -Wall -O2 -g3 -fno-omit-frame-pointer -DVERSION=$(PLUGINVERSION) -DXPLM200=1 -DXPLM210=1 -DAPL=0 -DIBM=0 -DLIN=1 -DXPLM300=1 -DXPLM301=1 -DXP11=1
# List of source files
SRC= \
	$(SOURCEDIR)/models.c \
	$(SOURCEDIR)/routes.c \
	$(SOURCEDIR)/vessels.c \
	$(SOURCEDIR)/assignments.c \
	$(SOURCEDIR)/route_settings.c \
	$(SOURCEDIR)/route_schedule.c \
	$(SOURCEDIR)/route_terminals.c \
	$(SOURCEDIR)/motion_profile.c \
	$(SOURCEDIR)/journey_leg.c \
	$(SOURCEDIR)/vessel_smoke.c \
	$(SOURCEDIR)/collision_avoidance.c \
	$(SOURCEDIR)/traffic_observer.c \
	$(SOURCEDIR)/traffic_passing.c \
	$(SOURCEDIR)/traffic_speed.c \
	$(SOURCEDIR)/traffic_berths.c \
	$(SOURCEDIR)/seatraffic.c

.PHONY: all build clean

# Make all
all:
	mkdir -p $(BUILDDIR)
	gcc $(CFLAGS) $(INCL) $(SRC) -o $(BUILDDIR)/$(TARGET) -lGLU -lGL -lm
	
# Make install
install:	
	mv $(BUILDDIR)/$(TARGET) $(CURDIR)/$(NAME)/64/$(TARGET)

# Make clean
clean:	
	rm -f $(BUILDDIR)/$(TARGET)
	rm -f $(CURDIR)/$(NAME)/64/$(TARGET)
