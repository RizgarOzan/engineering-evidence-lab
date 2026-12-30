CXX ?= g++
CXXFLAGS ?= -O2
FLAGS = -std=c++20 -Wall -Wextra -Wpedantic -Werror $(CXXFLAGS)
LOCKSTEP ?= ../lockstep-tactics
CORE = $(LOCKSTEP)/core
ENGINE = $(CORE)/src/world.cpp $(CORE)/src/replay.cpp
HEADERS = $(wildcard $(CORE)/include/lockstep/*.hpp)

.PHONY: all check engine-check report
all: .build/framecheck
.build:
	mkdir -p $@
.build/framecheck: framecheck.cpp | .build
	$(CXX) $(FLAGS) $< -o $@
.build/engine-check: framecheck.cpp $(ENGINE) $(HEADERS) | .build
	$(CXX) $(FLAGS) -DFRAMECHECK_ENGINE -I$(CORE)/include $< $(ENGINE) -o $@
.build/record: record.cpp $(ENGINE) $(HEADERS) | .build
	$(CXX) $(FLAGS) -I$(CORE)/include $< $(ENGINE) -o $@
check: .build/framecheck
	python3 -B tests.py
engine-check: check .build/engine-check .build/record
	python3 -B tests.py --engine
report: engine-check
	python3 -B report.py
.PHONY: sanitize
.build/engine-san: framecheck.cpp $(ENGINE) $(HEADERS) | .build
	$(CXX) $(FLAGS) -g -O1 -DFRAMECHECK_ENGINE -I$(CORE)/include -fsanitize=address,undefined -fno-sanitize-recover=all -fno-omit-frame-pointer -no-pie $< $(ENGINE) -o $@
sanitize: .build/engine-san .build/record
	ASAN_OPTIONS=detect_leaks=0 python3 -B tests.py --san
